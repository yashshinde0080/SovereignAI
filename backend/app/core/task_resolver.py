"""Task Resolver - Determines model task type dynamically"""
from typing import Dict, Any, List
from transformers import AutoConfig
from app.config import settings


# model_type families that are masked (bidirectional) LM even though their
# architecture class ends in "LMHeadModel".
_MASKED_FAMILIES = ("bert", "roberta", "albert", "deberta", "flaubert",
                    "distilbert", "camembert", "electra", "xlm", "rembert",
                    "funnel", "longformer", "big_bird", "modernbert", "mpnet",
                    "mobilebert", "squeezebert", "layoutlm", "canine",
                    "nystromformer", "reformer")

# Causal families used only when config.json carries no architectures[] at all.
_CAUSAL_FAMILIES = ("gpt", "llama", "qwen", "mistral", "mixtral", "gemma",
                    "phi", "falcon", "deepseek", "olmo", "granite", "minicpm",
                    "starcoder", "stablelm", "bloom", "opt", "cohere", "rwkv",
                    "mamba", "jamba", "nemotron", "persimmon", "glm", "smollm",
                    "internlm", "exaone", "solar", "dbrx", "arcee", "helium")
_VISION_FAMILIES = (
    "llava", "qwen2_5_vl", "qwen2.5-vl", "qwen2.5_vl", "qwen2_vl", "qwen2-vl",
    "qwen_vl", "qwen-vl", "minicpmv",
    "mllama", "idefics", "paligemma", "internvl", "pixtral", "phi3_v",
    "gemma3", "smolvlm", "fuyu",
)


class TaskResolver:
    """Resolves task capabilities from HuggingFace config"""

    @staticmethod
    def resolve(model_path: str) -> Dict[str, Any]:
        """Inspect model config and determine task descriptors"""
        try:
            config = AutoConfig.from_pretrained(model_path, trust_remote_code=settings.trust_remote_code, local_files_only=True)
        except Exception:
            try:
                config = AutoConfig.from_pretrained(model_path, trust_remote_code=settings.trust_remote_code)
            except Exception:
                # Provide a safe default for raw GGUF / unconfigured models
                return {
                    "model_path": model_path,
                    "architectures": ["CausalLM"],
                    "model_type": "unknown",
                    "task_type": "causal_lm",
                    "input_modality": "text",
                    "is_generative": True
                }

        architectures: List[str] = getattr(config, "architectures", [])
        model_type: str = getattr(config, "model_type", "").lower()
        is_encoder_decoder: bool = getattr(config, "is_encoder_decoder", False)

        # Default assumptions
        task_category = "unknown"
        input_modality = "text"
        is_generative = False

        def is_masked_family() -> bool:
            return any(fam in model_type for fam in _MASKED_FAMILIES)

        def is_vision_family() -> bool:
            return any(fam in model_type or fam in " ".join(architectures).lower() for fam in _VISION_FAMILIES)

        # Mapping common architecture suffixes
        if not architectures:
             # Fallback if architectures is empty — infer from model_type
             if is_vision_family():
                 task_category = "vision2seq"
                 input_modality = "multimodal"
                 is_generative = True
             elif is_masked_family():
                 task_category = "masked_lm"
             elif any(fam in model_type for fam in _CAUSAL_FAMILIES):
                 task_category = "causal_lm"
                 is_generative = True
        else:
            arch = architectures[0].lower()

            # Generative language modeling
            if "causallm" in arch:
                task_category = "causal_lm"
                is_generative = True
            elif "speechseq2seq" in arch or "whisper" in model_type:
                # Checked before the generic conditional-generation rule:
                # speech models are encoder-decoder with an audio input.
                task_category = "speech_seq2seq"
                input_modality = "audio"
                is_generative = True
            elif "seq2seqlm" in arch or "conditionalgeneration" in arch or "mtmodel" in arch:
                # Decoder-only models (Qwen3.5, etc.) use ForConditionalGeneration
                # in their arch name but are NOT encoder-decoder — route them to
                # causal_lm so they load via AutoModelForCausalLM, not Seq2Seq.
                if is_vision_family():
                    task_category = "vision2seq"
                    input_modality = "multimodal"
                    is_generative = True
                elif is_encoder_decoder:
                    task_category = "seq2seq_lm"
                else:
                    task_category = "causal_lm"
                is_generative = True
            elif "lmheadmodel" in arch or "modelwithlmhead" in arch:
                # GPT2LMHeadModel, FlaubertWithLMHeadModel, ...
                if is_masked_family():
                    task_category = "masked_lm"
                elif is_encoder_decoder:
                    task_category = "seq2seq_lm"
                    is_generative = True
                else:
                    task_category = "causal_lm"
                    is_generative = True
            elif "maskedlm" in arch:
                task_category = "masked_lm"

            # Classification
            elif "sequenceclassification" in arch:
                task_category = "sequence_classification"
            elif "tokenclassification" in arch:
                task_category = "token_classification"
            elif "multiplechoice" in arch:
                task_category = "multiple_choice"
            elif "nextsentenceprediction" in arch:
                task_category = "next_sentence"
            elif "videoclassification" in arch:
                task_category = "video_classification"
            elif "audioframeclassification" in arch:
                task_category = "audio_frame_classification"
            elif "audioxvector" in arch:
                task_category = "audio_xvector"
            elif "audiotokenization" in arch:
                task_category = "audio_tokenization"
                input_modality = "audio"
            elif "time series" in arch or "timesseries" in arch:
                task_category = "time_series_prediction"

            # Question Answering
            elif "questionanswering" in arch:
                task_category = "question_answering"
            elif "tablequestionanswering" in arch:
                task_category = "table_qa"
            elif "documentquestionanswering" in arch:
                task_category = "document_qa"
            elif "visualquestionanswering" in arch:
                task_category = "visual_qa"
                input_modality = "multimodal"

            # Vision tasks
            elif "imageclassification" in arch:
                task_category = "image_classification"
                input_modality = "image"
            elif "objectdetection" in arch:
                task_category = "object_detection"
                input_modality = "image"
            elif "zeroshotobjectdetection" in arch:
                task_category = "zero_shot_object_detection"
                input_modality = "image"
            elif "zeroshotimageclassification" in arch:
                task_category = "zero_shot_image_classification"
                input_modality = "image"
            elif "imagesegmentation" in arch:
                task_category = "image_segmentation"
                input_modality = "image"
            elif "semanticsegmentation" in arch:
                task_category = "semantic_segmentation"
                input_modality = "image"
            elif "instancesegmentation" in arch:
                task_category = "instance_segmentation"
                input_modality = "image"
            elif "depthestimation" in arch:
                task_category = "depth_estimation"
                input_modality = "image"
            elif "maskedimagemodeling" in arch:
                task_category = "masked_image_modeling"
                input_modality = "image"
            elif "imagetoimage" in arch:
                task_category = "image_to_image"
                input_modality = "image"
            elif "visionencoderdecoder" in arch:
                task_category = "vision2seq"
                input_modality = "multimodal"
                is_generative = True
            elif "vision2seq" in arch or "imagetexttotext" in arch or "llava" in model_type:
                task_category = "vision2seq"
                input_modality = "multimodal"
                is_generative = True

            # Audio tasks
            elif "audioclassification" in arch:
                task_category = "audio_classification"
                input_modality = "audio"
            elif "ctc" in arch:
                task_category = "ctc"
                input_modality = "audio"
            elif "speechseq2seq" in arch or "whisper" in model_type:
                task_category = "speech_seq2seq"
                input_modality = "audio"
                is_generative = True
            elif "texttospectrogram" in arch:
                task_category = "text_to_spectrogram"
            elif "texttowaveform" in arch:
                task_category = "text_to_waveform"

            # Embeddings and Encodings
            elif "pretraining" in arch:
                task_category = "pretraining"
            elif "model" in arch and not is_generative and task_category == "unknown":
                 # generic bare models (Backbone-only)
                 task_category = "text_encoding"

        # Additional heuristics: check for multimodal configs — only when
        # the architecture check above didn't already match a known task.
        # Without this guard, models like Qwen3.5 (text-only causal LM with
        # a vision_config stub in config.json) get misclassified as vision2seq.
        if task_category == "unknown" and (hasattr(config, "vision_config") or hasattr(config, "visual_config")):
            task_category = "vision2seq"
            input_modality = "multimodal"
            is_generative = True

        # Additional heuristics
        elif is_encoder_decoder and task_category == "unknown":
            task_category = "seq2seq_lm"
            is_generative = True

        # Last resort: the config has a recognised model_type but an
        # architectures[] we don't match (custom/remote-code classes). Every
        # generative HF release lands here as a causal LM, which is also what
        # the GGUF default assumes.
        if task_category == "unknown":
            task_category = "causal_lm"
            is_generative = True

        # Detect vision capabilities
        supports_vision = input_modality in ("image", "multimodal")
        vision_encoder = None
        if supports_vision:
            # Check for common vision encoder configs
            if hasattr(config, "vision_config") and hasattr(config.vision_config, "model_type"):
                vision_encoder = config.vision_config.model_type
            elif hasattr(config, "visual_config") and hasattr(config.visual_config, "model_type"):
                vision_encoder = config.visual_config.model_type
            elif "clip" in model_type.lower():
                vision_encoder = "clip"
            elif "siglip" in model_type.lower():
                vision_encoder = "siglip"
            elif "llava" in model_type.lower():
                vision_encoder = "clip"  # LLaVA typically uses CLIP

        return {
            "model_path": model_path,
            "architectures": architectures,
            "model_type": model_type,
            "task_type": task_category,
            "input_modality": input_modality,
            "multimodal_input": input_modality == "multimodal",
            "is_generative": is_generative,
            "supports_vision": supports_vision,
            "vision_encoder": vision_encoder,
            "context_window": getattr(config, "max_position_embeddings", None),
        }
