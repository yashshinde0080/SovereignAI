# SovereignAI Edge — Architecture Compatibility Matrix

> **Last updated**: 2026-11-23  
> **Source**: `app/core/task_resolver.py` (task detection), `app/core/task_router.py` (model class + execution)  
> **Transformers version**: 4.45+ (tested against 5.x)  
> **Coverage test**: `tests/test_arch_compatibility.py` — every row below is asserted.

Every architecture in this document **loads and runs**. Detection
(`TaskResolver`) picks the task, `TaskRouter` picks the matching
`AutoModelFor*` class, and the engine runs it:

- **Generative** tasks (`causal_lm`, `seq2seq_lm`, `speech_seq2seq`, `vision2seq`)
  run `model.generate()` and stream tokens.
- **Everything else** (masked LM, classification, QA, vision, audio, embeddings)
  runs one forward pass and is reported as a `predictions` list of
  `{label, score}` pairs. Chat clients get that list as JSON text.

**Detection priority**: `config.json` `architectures[]` → suffix match →
`model_type` fallback → `causal_lm` default for GGUF / unrecognised configs.

---

## Legend

| Column | Meaning |
|--------|---------|
| ✅ Full | Loads and runs in the FullRAM engine (default) |
| ✅ LS | Loads and runs in the LayerStream engine (layer-by-layer) |
| ⚠️ | Loads, forward pass untested for this family |
| N/A | Not applicable — the non-generative forward pass is used instead |
| - | Not applicable or untested |

---

## Causal LM (text generation)

All architectures auto‑detected via suffix `*ForCausalLM` / `*LMHeadModel`. FullRAM and LayerStream engines use `AutoModelForCausalLM.from_pretrained()`.

| HF Architecture Class | `model_type` | FullRAM | LayerStream | MoE | Notes |
|---|---|---|---|---|---|
| `LlamaForCausalLM` | `llama` | ✅ | ✅ | | Foundation — most tested |
| `MistralForCausalLM` | `mistral` | ✅ | ✅ | | Sliding window attention |
| `MixtralForCausalLM` | `mixtral` | ✅ | ✅ | ✅ | Top‑2 MoE |
| `Qwen2ForCausalLM` | `qwen2` | ✅ | ✅ | | High‑context, RoPE |
| `Qwen2MoeForCausalLM` | `qwen2_moe` | ✅ | ✅ | ✅ | Qwen2 MoE variant |
| `Qwen3ForCausalLM` | `qwen3` | ✅ | ✅ | | Qwen 3 series |
| `Qwen3_5ForCausalLM` | `qwen3_5` | ✅ | ✅ | | Hybrid attn (Qwen3.5) |
| `Qwen3MoeForCausalLM` | `qwen3_moe` | ✅ | ✅ | ✅ | Qwen3 MoE |
| `GemmaForCausalLM` | `gemma` | ✅ | ✅ | | Google Gemma |
| `Gemma2ForCausalLM` | `gemma2` | ✅ | ✅ | | Gemma2 — logit soft‑capping |
| `RecurrentGemmaForCausalLM` | `recurrent_gemma` | ✅ | ✅ | | State‑space + attn hybrid |
| `PhiForCausalLM` | `phi` | ✅ | ✅ | | Phi‑1 / Phi‑1.5 |
| `Phi3ForCausalLM` | `phi3` | ✅ | ✅ | | Phi‑3 mini/medium |
| `FalconForCausalLM` | `falcon` | ✅ | ⚠️ | | Uses `transformer.h.N` layer naming |
| `CohereForCausalLM` | `cohere` | ✅ | ✅ | | Cohere Command R |
| `OPTForCausalLM` | `opt` | ✅ | ✅ | | Meta OPT |
| `BloomForCausalLM` | `bloom` | ✅ | ✅ | | BigScience BLOOM |
| `StableLmForCausalLM` | `stablelm` | ✅ | ✅ | | Stability AI |
| `GPT2LMHeadModel` | `gpt2` | ✅ | ✅ | | GPT‑2 |
| `GPTNeoForCausalLM` | `gpt_neo` | ✅ | ✅ | | EleutherAI GPT‑Neo |
| `GPTNeoXForCausalLM` | `gpt_neox` | ✅ | ✅ | | EleutherAI GPT‑NeoX‑20B |
| `GPTJForCausalLM` | `gptj` | ✅ | ✅ | | EleutherAI GPT‑J |
| `Starcoder2ForCausalLM` | `starcoder2` | ✅ | ✅ | | HF StarCoder2 |
| `DeepseekV2ForCausalLM` | `deepseek_v2` | ✅ | ✅ | ✅ | DeepSeek V2 (MoE) |
| `DeepseekV3ForCausalLM` | `deepseek_v3` | ✅ | ✅ | ✅ | DeepSeek V3 (MoE) |
| `DeepseekV4ForCausalLM` | `deepseek_v4` | ✅ | ✅ | ✅ | DeepSeek V4 (MoE) |
| `DbrxForCausalLM` | `dbrx` | ✅ | ✅ | ✅ | Databricks DBRX (MoE) |
| `JambaForCausalLM` | `jamba` | ✅ | ✅ | ✅ | AI21 Jamba (MoE+SSM) |
| `OlmoForCausalLM` | `olmo` | ✅ | ✅ | | AI2 OLMo |
| `Olmo2ForCausalLM` | `olmo2` | ✅ | ✅ | | AI2 OLMo 2 |
| `Olmo3ForCausalLM` | `olmo3` | ✅ | ✅ | | AI2 OLMo 3 |
| `Exaone4ForCausalLM` | `exaone4` | ✅ | ✅ | | LG EXAONE 4 |
| `ExaoneMoeForCausalLM` | `exaone_moe` | ✅ | ✅ | ✅ | LG EXAONE MoE |
| `BitNetForCausalLM` | `bitnet` | ✅ | ⚠️ | | 1.58‑bit ternary weights |
| `MptForCausalLM` | `mpt` | ✅ | ⚠️ | | MosaicML MPT — ALiBi attn |
| `MambaForCausalLM` | `mamba` | ✅ | ⚠️ | | SSM — no attn, conv‑only |
| `Mamba2ForCausalLM` | `mamba2` | ✅ | ⚠️ | | Mamba 2 (SSM) |
| `GraniteForCausalLM` | `granite` | ✅ | ✅ | | IBM Granite |
| `GraniteMoeForCausalLM` | `granitemoe` | ✅ | ✅ | ✅ | IBM Granite MoE |
| `NemotronForCausalLM` | `nemotron` | ✅ | ✅ | | NVIDIA Nemotron |
| `PersimmonForCausalLM` | `persimmon` | ✅ | ✅ | | Adept Persimmon‑8B |
| `MinistralForCausalLM` | `ministral` | ✅ | ✅ | | Mistral Ministral |
| `SolarOpenForCausalLM` | `solar_open` | ✅ | ✅ | | Upstage SOLAR |
| `JetMoeForCausalLM` | `jetmoe` | ✅ | ✅ | ✅ | JetMoE (by my‑local‑dolphin) |
| `BambaForCausalLM` | `bamba` | ✅ | ✅ | | Bamba (SSM + attn) |
| `MiniCPM3ForCausalLM` | `minicpm3` | ✅ | ✅ | | MiniCPM‑3 |
| `GlmForCausalLM` | `glm` | ✅ | ✅ | | THUDM GLM |
| `Glm4ForCausalLM` | `glm4` | ✅ | ✅ | | THUDM GLM‑4 |
| `ZambaForCausalLM` | `zamba` | ✅ | ⚠️ | | Zyphra Zamba (SSM+attn) |
| `Zamba2ForCausalLM` | `zamba2` | ✅ | ⚠️ | | Zyphra Zamba 2 |
| `RwkvForCausalLM` | `rwkv` | ✅ | ⚠️ | | RWKV (RNN‑style) |
| `XGLMForCausalLM` | `xglm` | ✅ | ✅ | | Meta XGLM (multilingual) |
| `CodeGenForCausalLM` | `codegen` | ✅ | ✅ | | Salesforce CodeGen |
| `GPTBigCodeForCausalLM` | `gpt_bigcode` | ✅ | ✅ | | BigCode (SantaCoder, StarCoder) |
| `BioGptForCausalLM` | `biogpt` | ✅ | ✅ | | Microsoft BioGPT |
| `GitForCausalLM` | `git` | ✅ | ✅ | | Vision‑conditioned generation |
| `ApertusForCausalLM` | `apertus` | ✅ | ✅ | | Apertus |
| `ArceeForCausalLM` | `arcee` | ✅ | ✅ | | Arcee |
| `HeliumForCausalLM` | `helium` | ✅ | ✅ | | Helium |
| `DiffLlamaForCausalLM` | `diffllama` | ✅ | ✅ | | Diffusion‑augmented Llama |
| `BltForCausalLM` | `blt` | ✅ | ✅ | | Byte‑Level Transformer |
| `NanoChatForCausalLM` | `nanochat` | ✅ | ✅ | | NanoChat |
| `SmolLM3ForCausalLM` | `smollm3` | ✅ | ✅ | | HuggingFace SmolLM3 |
| `InternLM2ForCausalLM` | `internlm2` | ✅ | ✅ | | InternLM 2 |

---

## Masked LM (embedding / classification)

Loaded via `AutoModelForMaskedLM`. Runs a forward pass and reports top‑5
`{label, score}` predictions — no generation, no streaming.
|---| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `BertForMaskedLM` | `bert` | ✅ | N/A | No streaming for masked LMs |
| `RobertaForMaskedLM` | `roberta` | ✅ | N/A | |
| `AlbertForMaskedLM` | `albert` | ✅ | N/A | |
| `DebertaForMaskedLM` | `deberta` | ✅ | N/A | |
| `DebertaV2ForMaskedLM` | `deberta-v2` | ✅ | N/A | |
| `ModernBertForMaskedLM` | `modernbert` | ✅ | N/A | |
| `CamembertForMaskedLM` | `camembert` | ✅ | N/A | |
| `FlaubertWithLMHeadModel` | `flaubert` | ✅ | N/A | |
| `DistilBertForMaskedLM` | `distilbert` | ✅ | N/A | |
| `XLMRobertaForMaskedLM` | `xlm-roberta` | ✅ | N/A | |
| `CanineForMaskedLM` | `canine` | ✅ | N/A | |
| `LayoutLMForMaskedLM` | `layoutlm` | ✅ | N/A | |
| `LongformerForMaskedLM` | `longformer` | ✅ | N/A | |
| `ElectraForPreTraining` | `electra` | ✅ | N/A | |
| `MobileBertForMaskedLM` | `mobilebert` | ✅ | N/A | |
| `BigBirdForMaskedLM` | `big_bird` | ✅ | N/A | |
| `FunnelForPreTraining` | `funnel` | ✅ | N/A | |
| `NystromformerForMaskedLM` | `nystromformer` | ✅ | N/A | |
| `ReformerModelWithLMHead` | `reformer` | ✅ | N/A | |
| `RoFormerForCausalLM` | `roformer` | ✅ | N/A | Served as causal LM (see Causal LM table) |

---

## Seq2Seq LM

Loaded via `AutoModelForSeq2SeqLM`, generates and streams. Decoder‑only models whose arch name contains `ConditionalGeneration` are routed to `causal_lm` automatically (see Causal LM).

| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `T5ForConditionalGeneration` | `t5` | ✅ | N/A | Encoder‑decoder |
| `BartForConditionalGeneration` | `bart` | ✅ | N/A | |
| `MBartForConditionalGeneration` | `mbart` | ✅ | N/A | Multilingual BART |
| `PegasusForConditionalGeneration` | `pegasus` | ✅ | N/A | |
| `MarianMTModel` | `marian` | ✅ | N/A | |
| `MT5ForConditionalGeneration` | `mt5` | ✅ | N/A | Multilingual T5 |
| `FlanT5ForConditionalGeneration` | `flan-t5` | ✅ | N/A | |
| `LongT5ForConditionalGeneration` | `longt5` | ✅ | N/A | |
| `M2M100ForConditionalGeneration` | `m2m_100` | ✅ | N/A | |
| `BigBirdPegasusForConditionalGeneration` | `bigbird_pegasus` | ✅ | N/A | |
| `BlenderbotForConditionalGeneration` | `blenderbot` | ✅ | N/A | |
| `FSMTForConditionalGeneration` | `fsmt` | ✅ | N/A | |
| `LEDForConditionalGeneration` | `led` | ✅ | N/A | |
| `NllbMoeForConditionalGeneration` | `nllb-moe` | ✅ | N/A | MoE seq2seq |
| `PLBartForConditionalGeneration` | `plbart` | ✅ | N/A | |
| `SwitchTransformersForConditionalGeneration` | `switch_transformers` | ✅ | N/A | MoE seq2seq |
| `UMT5ForConditionalGeneration` | `umt5` | ✅ | N/A | |
| `SeamlessM4TForConditionalGeneration` | `seamless_m4t` | ✅ | N/A | Speech + text |
| `WhisperForConditionalGeneration` | `whisper` | ✅ | N/A | Speech‑to‑text; routed to Speech Seq2Seq |

---

## Speech Seq2Seq

Audio input, generated text output. The chat endpoint cannot supply audio — use `POST /v1/chat/execute` with `{"audio": <path>}`.

| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `WhisperForConditionalGeneration` | `whisper` | ✅ | N/A | Also in Seq2Seq |
| `Speech2TextForConditionalGeneration` | `speech_to_text` | ✅ | N/A | |
| `SpeechT5ForConditionalGeneration` | `speecht5` | ✅ | N/A | |

---

## Vision2Seq (multimodal)

Image input, generated text output. `vision2seq` loads via
`AutoModelForImageTextToText` (transformers 5) / `AutoModelForVision2Seq`
(transformers 4). LLaVA‑style models are detected as `vision2seq` (not
`causal_lm`) even though their class ends in `ForConditionalGeneration`, so
chat can gate image parts on the multimodal capability and route them through
the processor. Text-only chat still works through the same engine.

| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `LlavaForConditionalGeneration` | `llava` | ✅ | ⚠️ | Vision‑language |
| `LlavaNextForConditionalGeneration` | `llava_next` | ✅ | ⚠️ | |
| `Blip2ForConditionalGeneration` | `blip-2` | ✅ | N/A | Q‑former bridge |
| `VisionEncoderDecoderModel` | - | ✅ | N/A | Generic VED |
| `PaliGemmaForConditionalGeneration` | `paligemma` | ✅ | ⚠️ | |
| `FuyuForCausalLM` | `fuyu` | ✅ | ⚠️ | |

---

## Image Classification

Image in, `{label, score}` predictions out. Send via
`POST /v1/chat/execute` with `{"image": <path or URL>}`.

| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `ViTForImageClassification` | `vit` | ✅ | N/A | |
| `SwinForImageClassification` | `swin` | ✅ | N/A | |
| `DeiTForImageClassification` | `deit` | ✅ | N/A | |
| `BeitForImageClassification` | `beit` | ✅ | N/A | |
| `ConvNextForImageClassification` | `convnext` | ✅ | N/A | |
| `ResNetForImageClassification` | `resnet` | ✅ | N/A | |
| `EfficientNetForImageClassification` | `efficientnet` | ✅ | N/A | |
| `Dinov2ForImageClassification` | `dinov2` | ✅ | N/A | |

---

## Object Detection

Image in, detection logits out (reported as prediction scores; decoding boxes
is not implemented).

| HF Architecture Class | `model_type` | FullRAM | LayerStream | Notes |
|---|---|---|---|---|
| `DetrForObjectDetection` | `detr` | ✅ | N/A | |
| `YolosForObjectDetection` | `yolos` | ✅ | N/A | |

---

## Everything else

Any other task the resolver can name follows the transformers naming
convention: `sequence_classification` → `AutoModelForSequenceClassification`,
`semantic_segmentation` → `AutoModelForSemanticSegmentation`, and so on. An
unrecognised category falls back to `AutoModel`. All run a forward pass and
report top‑5 `{label, score}` predictions.

| Task | Auto class |
|---|---|
| `sequence_classification` | `AutoModelForSequenceClassification` |
| `token_classification` | `AutoModelForTokenClassification` |
| `question_answering` | `AutoModelForQuestionAnswering` |
| `multiple_choice` | `AutoModelForMultipleChoice` |
| `next_sentence` | `AutoModelForNextSentencePrediction` |
| `pretraining` | `AutoModelForPreTraining` |
| `ctc` | `AutoModelForCTC` |
| `audio_classification` | `AutoModelForAudioClassification` |
| `audio_frame_classification` | `AutoModelForAudioFrameClassification` |
| `audio_xvector` | `AutoModelForAudioXVector` |
| `audio_tokenization` | `AutoModelForAudioTokenization` |
| `table_qa` | `AutoModelForTableQuestionAnswering` |
| `document_qa` | `AutoModelForDocumentQuestionAnswering` |
| `visual_qa` | `AutoModelForVisualQuestionAnswering` |
| `semantic_segmentation` | `AutoModelForSemanticSegmentation` |
| `instance_segmentation` | `AutoModelForInstanceSegmentation` |
| `image_segmentation` | `AutoModelForImageSegmentation` |
| `zero_shot_object_detection` | `AutoModelForZeroShotObjectDetection` |
| `zero_shot_image_classification` | `AutoModelForZeroShotImageClassification` |
| `depth_estimation` | `AutoModelForDepthEstimation` |
| `masked_image_modeling` | `AutoModelForMaskedImageModeling` |
| `image_to_image` | `AutoModelForImageToImage` |
| `video_classification` | `AutoModelForVideoClassification` |
| `text_to_spectrogram` | `AutoModelForTextToSpectrogram` |
| `text_to_waveform` | `AutoModelForTextToWaveform` |
| `text_encoding` | `AutoModelForTextEncoding` |

---

## FAQ

**Q: How does detection actually work?**  
A: `app/core/task_resolver.py` reads `config.json`: (1) architecture suffix match (any `*ForCausalLM` → `causal_lm`, etc.), (2) `model_type` heuristics, (3) `causal_lm` default for raw GGUF or an unrecognised config.

**Q: My architecture isn't listed — will it work?**  
A: Yes. An unknown `architectures[]` entry falls back to `causal_lm` (loadable with `AutoModelForCausalLM`), and any unknown task category resolves through the `AutoModelFor<Task>` naming convention, then `AutoModel`.

**Q: How do I run a non‑generative model?**  
A: `POST /v1/chat/execute` with `{"prompt": "..."}` for text, or `{"image": ...}` / `{"audio": ...}` for image and audio tasks. The response carries a `predictions` list of `{label, score}` pairs. Chat‑completions requests work too: the forward pass result arrives as a single message.

**Q: What does "LayerStream: ⚠️" mean?**  
A: The architecture loads and runs, but LayerStream's manual layer-by-layer loop hasn't been validated for that family. Non‑standard layer internals (SSM, MoE hierarchies, ALiBi, custom norms) may need minor `layer_executor.py` adjustments.

**Q: Can I add a missing entry?**  
A: (1) Extend the mapping in `app/core/task_resolver.py`. (2) Add the class to `_CLASS_NAMES` in `app/core/task_router.py` if it doesn't follow the naming convention. (3) Add a row to `tests/test_arch_compatibility.py`. (4) Update this doc.
