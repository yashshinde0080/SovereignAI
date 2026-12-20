"""FullRAM Execution Engine"""
import asyncio
import json
import time
import os
import logging
from typing import Dict, Any, AsyncGenerator, Optional

logger = logging.getLogger(__name__)

import torch

# Use all logical CPU cores for generation. PyTorch defaults to 1 thread;
# even torch.set_num_threads(None) leaves it at 1 on many builds. We set it
# once at import so every load gets full-CPU generation.
try:
    torch.set_num_threads(max(1, os.cpu_count() or 1))
except Exception:
    pass
# ponytail: import-time side effect; ceiling = a shared library importing this
# module mid-process. Upgrade path: move to settings.service + explicit call
# in ModelManager.initialize().
from transformers import (
    AutoProcessor, AutoTokenizer,
    TextIteratorStreamer, AutoImageProcessor, GenerationConfig,
)
from threading import Thread
import psutil

from app.engines.base import BaseEngine
from app.core.task_resolver import TaskResolver
from app.core.task_router import TaskRouter
from app.config import settings


class _IkModelWrapper:
    """Thin wrapper: IkLlama -> llama_cpp.Llama API subset used by FullRAMEngine."""
    def __init__(self, inner):
        self._inner = inner

    def create_chat_completion(self, messages, **kwargs):
        kwargs.pop("stream", None)  # ik_llama.cpp doesn't support stream
        return self._inner.create_chat_completion(messages=messages, **kwargs)

    def __call__(self, prompt, **kwargs):
        max_tokens = kwargs.pop("max_tokens", 512)
        tokens = self._inner.tokenize(prompt)
        out = self._inner.generate(tokens, max_tokens=max_tokens)
        text = self._inner.detokenize(out)
        if isinstance(text, bytes):
            text = text.decode("utf-8", errors="replace")
        return {"choices": [{"text": text}], "usage": {"completion_tokens": len(out)}}

class FullRAMEngine(BaseEngine):
    """Full RAM inference engine - loads entire model into memory dynamically"""
    
    def __init__(self, model_path: str, hardware: Dict[str, Any], memory_manager: Any, task_metadata: Optional[Dict[str, Any]] = None):
        super().__init__(model_path, hardware, memory_manager)
        self.mode = "fullram"
        self.experimental = False
        self.processor = None
        self.tokenizer = None
        self.model = None
        self.task_metadata = task_metadata or {}
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
    
    async def load(self):
        """Load model into RAM dynamically based on task"""
        start_time = time.time()
        
        try:
            # 1. Resolve task (use pre-resolved metadata from EngineFactory when available)
            if not self.task_metadata:
                self.task_metadata = TaskResolver.resolve(self.model_path)
            task_type = self.task_metadata["task_type"]
            input_modality = self.task_metadata["input_modality"]
            is_generative = self.task_metadata["is_generative"]
            
            # 2. Get Appropriate Class — fails loudly for tasks no engine runs
            model_class = TaskRouter.get_model_class(task_type)
            
            model_kwargs = {
                # Remote code execution is gated behind an explicit opt-in
                # (settings.trust_remote_code / SOVEREIGN_TRUST_REMOTE_CODE).
                "trust_remote_code": settings.trust_remote_code,
                "low_cpu_mem_usage": True,
                "ignore_mismatched_sizes": True
            }
            
            # transformers renamed torch_dtype -> dtype in 4.56. `from_pretrained`
            # only strips kwargs it recognises, so the wrong one for the
            # installed version falls through into the model constructor and
            # every load dies with "...__init__() got an unexpected keyword
            # argument 'dtype'". requirements pin 4.45.2 (torch_dtype).
            import transformers as _transformers
            try:
                _tf_version = tuple(
                    int(p) for p in _transformers.__version__.split(".")[:2]
                )
            except ValueError:
                # e.g. "5.3.0.dev0" is fine, but be defensive about odd builds
                _tf_version = (4, 45)
            _dtype_key = "dtype" if _tf_version >= (4, 56) else "torch_dtype"

            if self.device == "cuda":
                model_kwargs["device_map"] = "auto"
                model_kwargs[_dtype_key] = torch.float16
            else:
                model_kwargs["device_map"] = "cpu"
                # bfloat16 is what most HF checkpoints are stored in, so no
                # conversion copy: measured 0.8 s load / 1.44 GB peak vs
                # 1.4 s / 2.28 GB for float16 on CPU (same tok/s).
                model_kwargs[_dtype_key] = torch.bfloat16
                
            if self.model_path.endswith(".gguf") or self.model_path.endswith(".gguf.enc"):
                model_dir = os.path.dirname(self.model_path)
                model_kwargs["gguf_file"] = os.path.basename(self.model_path)
                # GGUF loading relies heavily on AutoConfig dynamic bridging locally
                self.model = model_class.from_pretrained(model_dir, **model_kwargs)
            else:
                # torch < 2.6 refuses .bin checkpoints (CVE-2025-32434); convert to safetensors first
                from app.engines.shared.safetensors import ensure_safetensors
                ensure_safetensors(self.model_path)
                self.model = model_class.from_pretrained(
                    self.model_path,
                    **model_kwargs
                )
            
            # 3. Load Processors
            if input_modality == "text" or is_generative:
                try:
                     tok_kwargs = {
                         "trust_remote_code": settings.trust_remote_code,
                     }
                     if self.model_path.endswith(".gguf") or self.model_path.endswith(".gguf.enc"):
                         tok_kwargs["gguf_file"] = os.path.basename(self.model_path)
                         tok_dir = os.path.dirname(self.model_path)
                     else:
                         tok_dir = self.model_path
                     
                     self.tokenizer = AutoTokenizer.from_pretrained(tok_dir, **tok_kwargs)
                     if not self.tokenizer.pad_token:
                         self.tokenizer.pad_token = self.tokenizer.eos_token
                     # GGUF tokenizers often carry a bogus EOS id (or none), so
                     # generation never stops — the "hii ... hii ..." loop. Force
                     # a real stop set: tokenizer eos + the ChatML end marker.
                     try:
                         _ids = []
                         if self.tokenizer.eos_token_id is not None:
                             _ids.append(int(self.tokenizer.eos_token_id))
                         _imend = self.tokenizer.convert_tokens_to_ids(
                             "<" + "|im_end" + "|>")
                         if isinstance(_imend, int) and _imend >= 0:
                             _ids.append(_imend)
                         if _ids:
                             _cfg = GenerationConfig.from_model_config(self.model.config)
                             _cfg.eos_token_id = sorted(set(_ids))
                             _cfg.pad_token_id = self.tokenizer.pad_token_id
                             self.model.generation_config = _cfg
                     except Exception as ge:
                         logger.debug("generation_config eos fixup skipped: %s", ge)
                except Exception as e:
                     logger.warning("Failed loading tokenizer from repo natively: %s", e)
                     # Model loaded but tokenizer didn't — generate() will fail
                     # with a clear error if the caller tries to use text input.
                     
            if input_modality in ["image", "multimodal"]:
                try:
                    self.processor = AutoProcessor.from_pretrained(
                        self.model_path, trust_remote_code=settings.trust_remote_code
                    )
                except Exception:
                    try:
                        self.processor = AutoImageProcessor.from_pretrained(
                            self.model_path, trust_remote_code=settings.trust_remote_code
                        )
                    except Exception:
                        raise RuntimeError("Missing required processor for vision task")
            
            if input_modality == "audio":
                try:
                    self.processor = AutoProcessor.from_pretrained(
                        self.model_path, trust_remote_code=settings.trust_remote_code
                    )
                except Exception:
                    raise RuntimeError("Missing processor for audio task")
                
            self.loaded = True
            self.stats["load_time"] = time.time() - start_time
            logger.info("Loaded %s [%s] in %s on %s", self.model_path, task_type, self.mode, self.device)
            
        except Exception as e:
            self.loaded = False
            msg = str(e)
            # llama.cpp is GGUF's native runtime: if the transformers GGUF
            # bridge can't read it (unknown arch such as qwen35, IQ2_BN, ...)
            # hand the file to llama.cpp / ik_llama.cpp instead of failing.
            if self.model_path.endswith(".gguf") or "not supported yet" in msg:
                # Check if this is an ik_llama.cpp-only model (IQ2_BN, etc.)
                basename = os.path.basename(self.model_path).lower()
                is_ik_only = any(tag in basename for tag in ("iq2_bn", "iq2_bnr4", "iq2_bn_r4"))
                
                # Try ik_llama.cpp first (handles BitNet / IQ2_BN models)
                try:
                    from ik_llama_cpp import IkLlama
                    logger.info("ik_llama.cpp: loading %s", self.model_path)
                    self.model = _IkModelWrapper(IkLlama(model_path=self.model_path, n_ctx=2048, verbose=False))
                    self.is_llama_cpp = True
                    self.is_ik_backend = True
                    self.loaded = True
                    self.task_metadata = {"task_type": "causal_lm", "is_generative": True, "input_modality": "text"}
                    self.stats["load_time"] = time.time() - start_time
                    logger.info("Loaded %s [ik_llama.cpp] in %s", self.model_path, self.mode)
                    return
                except ImportError:
                    logger.info("ik_llama.cpp not installed, trying llama_cpp fallback")
                except Exception as ik_err:
                    logger.warning("ik_llama.cpp fallback failed: %s", ik_err)

                # Fall back to standard llama_cpp
                try:
                    from llama_cpp import Llama
                    logger.info("llama_cpp fallback: loading %s", self.model_path)
                    self.model = Llama(model_path=self.model_path, n_ctx=2048, verbose=False)
                    self.is_llama_cpp = True
                    self.loaded = True
                    self.task_metadata = {"task_type": "causal_lm", "is_generative": True, "input_modality": "text"}
                    self.stats["load_time"] = time.time() - start_time
                    logger.info("Loaded %s [llama_cpp fallback] in %s", self.model_path, self.mode)
                    return
                except Exception as llama_err:
                    logger.warning("llama_cpp fallback failed: %s", llama_err)

                # Both backends failed — give a targeted error
                if is_ik_only:
                    raise RuntimeError(
                        "This model uses IQ2_BN quantization which requires ik_llama.cpp (a fork), "
                        "not standard llama.cpp or Transformers. Use a standard GGUF quantization "
                        "(Q4_K_M, Q5_K_M, Q8_0) or a supported architecture."
                    )
                raise RuntimeError(
                    "Model architecture not supported by PyTorch/Transformers or llama-cpp-python. "
                    "Use a GGUF model quantized from a standard architecture (Llama, Mistral, "
                    "Qwen2, Gemma, Phi-3, Falcon, DeepSeek, etc.). Check the error above for "
                    "the specific architecture name that failed."
                )
            raise RuntimeError(f"Failed to load model dynamically: {e}")
    
    async def unload(self):
        """Unload model from RAM"""
        if self.model:
            del self.model
            self.model = None

        if self.tokenizer:
            del self.tokenizer
            self.tokenizer = None

        if self.processor:
            del self.processor
            self.processor = None

        if torch.cuda.is_available():
            await asyncio.to_thread(torch.cuda.empty_cache)

        self.loaded = False
    
    async def generate(self, input_data: Any, **kwargs) -> Dict[str, Any]:
        """Unified Execute Endpoint"""
        if not self.loaded:
            raise RuntimeError("Model not loaded")
            
        task_type = self.task_metadata["task_type"]
        is_generative = self.task_metadata["is_generative"]
        modality = self.task_metadata["input_modality"]
        
        start_time = time.perf_counter()
        
        if getattr(self, "is_llama_cpp", False):
            import asyncio
            if isinstance(input_data, list) or (isinstance(input_data, dict) and "messages" in input_data):
                msgs = input_data if isinstance(input_data, list) else input_data["messages"]
                res = await asyncio.to_thread(self.model.create_chat_completion, messages=msgs, max_tokens=kwargs.get("max_tokens", 512))
                output_res = res["choices"][0]["message"]["content"]
                tokens = res["usage"]["completion_tokens"]
            else:
                prompt = input_data if isinstance(input_data, str) else input_data.get("prompt", "")
                res = await asyncio.to_thread(self.model, prompt, max_tokens=kwargs.get("max_tokens", 512))
                output_res = res["choices"][0]["text"]
                tokens = res["usage"]["completion_tokens"]
                
            return {
                "model_name": os.path.basename(self.model_path),
                "task_type": task_type,
                "mode": self.mode,
                "input": "provided inputs", 
                "output": output_res,
                "confidence": "1.0000",
                "metadata": {
                    "ram_usage": f"{self.get_memory_usage()['ram_used_gb']:.2f}GB",
                    "latency": f"{time.perf_counter() - start_time:.3f}s",
                    "tokens_generated": str(tokens)
                }
            }

        # 1. Process inputs dynamically
        processed_inputs = {}
        prompt_tokens = 0

        # Chat API hands local engines a rendered prompt string; /execute hands
        # a dict. Task-specific dict fields (question, image, audio) can only be
        # read when the caller actually sent a dict.
        fields = input_data if isinstance(input_data, dict) else {}

        # Determine modality-based input processing
        if task_type == "question_answering":
             prompt = fields.get("question") or (input_data if isinstance(input_data, str) else "")
             context = fields.get("context", "")
             processed_inputs = self.tokenizer(prompt, context, return_tensors="pt")
             prompt_tokens = processed_inputs.input_ids.shape[1]
             
        elif modality == "image":
             images = fields.get("images") or ([fields["image"]] if fields.get("image") is not None else [])
             if not images:
                 raise RuntimeError(
                     "This model needs an image input: POST /v1/chat/execute with {\"image\": <path or URL>}."
                 )
             processed_inputs = self.processor(images=images, return_tensors="pt")
             
        elif modality == "audio":
             audio = fields.get("audio")
             if audio is None:
                 raise RuntimeError(
                     "This model needs an audio input: POST /v1/chat/execute with {\"audio\": <path>}."
                 )
             processed_inputs = self.processor(audio=audio, return_tensors="pt")
             
        elif modality == "multimodal":
             if isinstance(input_data, str):
                 prompt = input_data
                 images = []
             elif isinstance(input_data, list):
                 if self.tokenizer:
                     prompt = self.tokenizer.apply_chat_template(
                         input_data, tokenize=False, add_generation_prompt=True
                     )
                 else:
                     prompt = str(input_data)
                 images = []
             else:
                 images = fields.get("images") or ([fields["image"]] if fields.get("image") is not None else [])
                 if "messages" in input_data and self.tokenizer:
                     prompt = self.tokenizer.apply_chat_template(
                         input_data["messages"], tokenize=False, add_generation_prompt=True
                     )
                 else:
                     prompt = fields.get("prompt", "")
             
             if images and self.processor:
                 chat_prompt = self._multimodal_prompt(prompt, images)
                 processed_inputs = self.processor(text=chat_prompt, images=images, return_tensors="pt")
             elif self.tokenizer:
                 processed_inputs = self.tokenizer(prompt, return_tensors="pt")
             else:
                 raise RuntimeError("No tokenizer or processor found for text input in multimodal mode.")
             
             prompt_tokens = processed_inputs.input_ids.shape[1] if hasattr(processed_inputs, "input_ids") else 0
             
        else: # Default: Text
             if not self.tokenizer:
                 raise RuntimeError("Model requires a tokenizer but none was loaded.")
             
             if isinstance(input_data, list):
                 # Assume chat messages
                 prompt = self.tokenizer.apply_chat_template(input_data, tokenize=False, add_generation_prompt=True)
             elif isinstance(input_data, dict) and "messages" in input_data:
                 prompt = self.tokenizer.apply_chat_template(input_data["messages"], tokenize=False, add_generation_prompt=True)
             else:
                 prompt = input_data if isinstance(input_data, str) else input_data.get("prompt", "")
                 
             processed_inputs = self.tokenizer(prompt, return_tensors="pt")
             prompt_tokens = processed_inputs.input_ids.shape[1]
             
        if is_generative:
             max_tokens = kwargs.get("max_tokens", 512)
             temperature = kwargs.get("temperature", 0.7)
             top_p = kwargs.get("top_p", 0.9)

             gen_kwargs = {
                 "max_new_tokens": max_tokens,
                 "temperature": temperature if temperature > 0 else 1.0,
                 "do_sample": temperature > 0,
                 "top_p": top_p,
                 "repetition_penalty": kwargs.get("repetition_penalty", 1.1)
             }
             if self.tokenizer and self.tokenizer.eos_token_id is not None:
                 # Load-time generation_config may hold a wider stop set
                 # (tokenizer eos + im_end); only fall back to the bare
                 # tokenizer eos when it has none.
                 gc_eos = getattr(getattr(self.model, "generation_config", None), "eos_token_id", None)
                 if not gc_eos:
                     gen_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
                 gen_kwargs["pad_token_id"] = self.tokenizer.eos_token_id
             processed_inputs["generation_kwargs"] = gen_kwargs

        # 2. Route Execution via TaskRouter for unified logic
        result = await TaskRouter.execute(
            model=self.model,
            task_metadata=self.task_metadata,
            inputs=processed_inputs,
            device=self.device
        )

        # Non-generative tasks (masked LM, classification, QA, vision, audio,
        # embeddings) run a single forward pass and report predictions.
        if result.get("kind") == "forward":
            return self._format_forward(result.get("output"), task_type, start_time)

        # 3. Process output (generative).
        output_res = result.get("output")
        confidence = result.get("confidence", 1.0)
        completion_tokens = 0
        predictions = []
        message = None
        finish_reason = "stop"
        
        output_ids = output_res[0]  # TaskRouter returns output_ids for generative
        # Strip the prompt for all generative modalities; prompt_tokens == 0 is
        # a no-op. Previously only text was sliced, so multimodal (e.g. Qwen3.5)
        # echoed the whole rendered prompt in the response.
        if prompt_tokens > 0 and len(output_ids) >= prompt_tokens:
            output_ids = output_ids[prompt_tokens:]
        
        output_res = self.tokenizer.decode(output_ids, skip_special_tokens=True)
        completion_tokens = len(output_ids)
        # Honest truncation signal: hitting max_new_tokens means "length".
        # (Previously always reported "stop", which hid thinking-mode
        # truncation — reasoning eats the whole budget and content comes
        # out empty.)
        if completion_tokens >= max_tokens:
            finish_reason = "length"

        elapsed = time.perf_counter() - start_time
        
        return {
            "model_name": self.model_path.split("/")[-1] if "/" in self.model_path else self.model_path.split("\\")[-1],
            "task_type": task_type,
            "mode": self.mode,
            "input": "provided inputs", 
            "output": output_res,
            "finish_reason": finish_reason,
            "confidence": f"{confidence:.4f}",
            "predictions": predictions,
            "message": message,
            "metadata": {
                "ram_usage": f"{self.get_memory_usage()['ram_used_gb']:.2f}GB",
                "latency": f"{elapsed:.3f}s",
                "tokens_generated": str(completion_tokens)
            }
        }
    
    def _format_forward(self, output, task_type: str, start_time: float) -> Dict[str, Any]:
        """Shape a single forward pass into the unified response envelope.

        Reports top-k index/score pairs from whatever tensor the head
        produced — logits for classification/masked LM, start/end logits for
        extractive QA, hidden states for embeddings. No task-specific
        interpretation beyond that, so any head works.
        """
        predictions = []
        tensor = getattr(output, "logits", None)
        if tensor is None and isinstance(output, dict) and output:
            first = next(iter(output.values()))
            tensor = first if torch.is_tensor(first) else None
        if tensor is None:
            for attr in ("start_logits", "end_logits", "last_hidden_state",
                         "pooler_output", "embeddings"):
                candidate = getattr(output, attr, None)
                if torch.is_tensor(candidate):
                    tensor = candidate
                    break
        if torch.is_tensor(tensor):
            flat = tensor.detach().float().reshape(-1, tensor.shape[-1])
            if flat.shape[-1] > 1:
                scores, indices = flat[-1].topk(min(5, flat.shape[-1]))
                predictions = [
                    {"label": str(int(i)), "score": round(float(s), 6)}
                    for i, s in zip(indices.tolist(), scores.tolist())
                ]
            else:
                predictions = [{"label": "score", "score": round(float(flat[-1, 0]), 6)}]

        elapsed = time.perf_counter() - start_time
        return {
            "model_name": os.path.basename(self.model_path),
            "task_type": task_type,
            "mode": self.mode,
            "input": "provided inputs",
            # Chat clients render "output" as text; /execute keeps the
            # structured "predictions" list alongside it.
            "output": json.dumps(predictions),
            "finish_reason": "stop",
            "confidence": f"{predictions[0]['score']:.4f}" if predictions else "0.0000",
            "predictions": predictions,
            "message": None,
            "metadata": {
                "ram_usage": f"{self.get_memory_usage()['ram_used_gb']:.2f}GB",
                "latency": f"{elapsed:.3f}s",
                "tokens_generated": "0"
            }
        }

    async def generate_stream(self, input_data: Any, **kwargs) -> AsyncGenerator[Dict[str, Any], None]:
        """Streaming endpoint for generative models"""
        if not self.task_metadata.get("is_generative"):
            raise RuntimeError("Selected model does not support streaming generation.")
            
        if not self.loaded:
            raise RuntimeError("Model not loaded")

        if getattr(self, "is_llama_cpp", False):
            if isinstance(input_data, list) or (isinstance(input_data, dict) and "messages" in input_data):
                msgs = input_data if isinstance(input_data, list) else input_data["messages"]

                if getattr(self, "is_ik_backend", False):
                    # ik_llama.cpp doesn't support streaming — yield full output
                    res = self.model.create_chat_completion(
                        messages=msgs, max_tokens=kwargs.get("max_tokens", 512)
                    )
                    yield {"token": res["choices"][0]["message"]["content"], "finish_reason": None}
                else:
                    for chunk in self.model.create_chat_completion(
                        messages=msgs, max_tokens=kwargs.get("max_tokens", 512), stream=True
                    ):
                        delta = chunk["choices"][0].get("delta", {})
                        if "content" in delta:
                            yield {"token": delta["content"], "finish_reason": None}
            else:
                prompt = input_data if isinstance(input_data, str) else input_data.get("prompt", "")
                if getattr(self, "is_ik_backend", False):
                    res = self.model(prompt, max_tokens=kwargs.get("max_tokens", 512))
                    yield {"token": res["choices"][0]["text"], "finish_reason": None}
                else:
                    for chunk in self.model(prompt, max_tokens=kwargs.get("max_tokens", 512), stream=True):
                        text = chunk["choices"][0].get("text", "")
                        if text:
                            yield {"token": text, "finish_reason": None}
            yield {"token": "", "finish_reason": "stop"}
            return

        # 1. Process inputs
        if not self.tokenizer:
            raise RuntimeError("Model requires a tokenizer but none was loaded.")
            
        images = []
        if isinstance(input_data, list):
            # Assume chat messages
            prompt = self.tokenizer.apply_chat_template(input_data, tokenize=False, add_generation_prompt=True)
        elif isinstance(input_data, dict) and "messages" in input_data:
            prompt = self.tokenizer.apply_chat_template(input_data["messages"], tokenize=False, add_generation_prompt=True)
        elif isinstance(input_data, dict):
            prompt = input_data.get("prompt", "")
            images = input_data.get("images") or []
        else:
            prompt = input_data if isinstance(input_data, str) else ""

        if images:
            if not self.processor or self.task_metadata.get("input_modality") != "multimodal":
                raise RuntimeError("The loaded model has no supported multimodal processor.")
            inputs = self.processor(text=self._multimodal_prompt(prompt, images), images=images, return_tensors="pt")
        else:
            inputs = self.tokenizer(prompt, return_tensors="pt")
        inputs = {k: v.to(self.device) for k, v in inputs.items()}
        
        # 2. Setup streamer
        streamer = TextIteratorStreamer(self.tokenizer, skip_prompt=True, skip_special_tokens=True)
        
        max_tokens = kwargs.get("max_tokens", 512)
        temperature = kwargs.get("temperature", 0.7)
        top_p = kwargs.get("top_p", 0.9)
        
        gen_kwargs = {
            **inputs,
            "streamer": streamer,
            "max_new_tokens": max_tokens,
            "temperature": temperature if temperature > 0 else 1.0,
            "do_sample": temperature > 0,
            "top_p": top_p,
            "repetition_penalty": kwargs.get("repetition_penalty", 1.1)
        }

        if self.tokenizer and self.tokenizer.eos_token_id is not None:
            # See generate(): preserve the load-time stop set when present.
            gc_eos = getattr(getattr(self.model, "generation_config", None), "eos_token_id", None)
            if not gc_eos:
                gen_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
            gen_kwargs["pad_token_id"] = self.tokenizer.eos_token_id

        # 3. Run generation in a thread that ALWAYS closes the streamer.
        # An unclosed TextIteratorStreamer blocked the token loop forever on
        # any generate() error — the SSE never reached [DONE] and the UI sat
        # on "Stop"/typing dots.
        gen_error = []

        def _run():
            try:
                self.model.generate(**gen_kwargs)
            except Exception as e:
                gen_error.append(e)
                streamer.end()

        thread = Thread(target=_run, daemon=True)
        thread.start()

        # 4. Yield tokens
        for new_text in streamer:
            yield {"token": new_text, "finish_reason": None}

        thread.join(timeout=5)
        if gen_error:
            logger.error("FullRAM streamed generation failed: %s", gen_error[0])
            yield {"token": "", "finish_reason": "error"}
        else:
            yield {"token": "", "finish_reason": "stop"}

    def _multimodal_prompt(self, prompt: str, images: list) -> str:
        """Let vision processors insert their own image tokens (Qwen2.5-VL etc.)."""
        template = getattr(self.processor, "apply_chat_template", None)
        if not template:
            return prompt
        content = [{"type": "image"} for _ in images]
        if prompt:
            content.append({"type": "text", "text": prompt})
        try:
            return template(
                [{"role": "user", "content": content}],
                tokenize=False,
                add_generation_prompt=True,
            )
        except Exception:
            return prompt

    def get_memory_usage(self) -> Dict[str, Any]:
        process = psutil.Process()
        usage = {
            "ram_used_gb": process.memory_info().rss / (1024**3),
            "peak_ram_gb": process.memory_info().peak_wset / (1024**3) if hasattr(process.memory_info(), 'peak_wset') else 0,
            "kv_cache_mb": 0
        }
        if torch.cuda.is_available():
            usage["vram_used_mb"] = torch.cuda.memory_allocated() / (1024**2)
            usage["vram_peak_mb"] = torch.cuda.max_memory_allocated() / (1024**2)
        return usage
