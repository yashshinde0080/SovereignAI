"""Every task type in APP_ARCH_COMPATIBILITY.md must resolve to a loadable class.

Detection (TaskResolver) and loading (TaskRouter.get_model_class) are checked
against each documented architecture family, then one non-generative model is
driven end to end through FullRAMEngine to prove a forward pass is reported
instead of raising. Offline, no downloads.
"""
from pathlib import Path
import types

import pytest
import torch
from transformers import AutoModelForMaskedLM, BertConfig

from app.core.task_resolver import TaskResolver
from app.core.task_router import TaskRouter
from app.engines.fullram.executor import FullRAMEngine


# Architecture class -> (expected task_type, expected modality, generative?)
DOCUMENTED_ARCHS = {
    "LlamaForCausalLM": ("causal_lm", "text", True),
    "MixtralForCausalLM": ("causal_lm", "text", True),
    "Qwen3_5ForCausalLM": ("causal_lm", "text", True),
    "DeepseekV3ForCausalLM": ("causal_lm", "text", True),
    "GPT2LMHeadModel": ("causal_lm", "text", True),
    "GPTNeoXForCausalLM": ("causal_lm", "text", True),
    "MambaForCausalLM": ("causal_lm", "text", True),
    "CohereForCausalLM": ("causal_lm", "text", True),
    "BertForMaskedLM": ("masked_lm", "text", False),
    "RobertaForMaskedLM": ("masked_lm", "text", False),
    "ModernBertForMaskedLM": ("masked_lm", "text", False),
    "DistilBertForMaskedLM": ("masked_lm", "text", False),
    "DebertaV2ForMaskedLM": ("masked_lm", "text", False),
    "ElectraForPreTraining": ("pretraining", "text", False),
    "T5ForConditionalGeneration": ("causal_lm", "text", True),
    "MarianMTModel": ("seq2seq_lm", "text", True),
    "WhisperForConditionalGeneration": ("speech_seq2seq", "audio", True),
    "SpeechSeq2SeqForConditionalGeneration": ("speech_seq2seq", "audio", True),
    "LlavaForConditionalGeneration": ("vision2seq", "multimodal", True),
    "LlavaNextForConditionalGeneration": ("vision2seq", "multimodal", True),
    "VisionEncoderDecoderModel": ("vision2seq", "multimodal", True),
    "LlavaForVision2Seq": ("vision2seq", "multimodal", True),
    "ViTForImageClassification": ("image_classification", "image", False),
    "SwinForImageClassification": ("image_classification", "image", False),
    "DetrForObjectDetection": ("object_detection", "image", False),
    "YolosForObjectDetection": ("object_detection", "image", False),
    "VitForSemanticSegmentation": ("semantic_segmentation", "image", False),
    "BertForSequenceClassification": ("sequence_classification", "text", False),
    "BertForTokenClassification": ("token_classification", "text", False),
    "BertForQuestionAnswering": ("question_answering", "text", False),
    "BertForNextSentencePrediction": ("next_sentence", "text", False),
    "BertForMultipleChoice": ("multiple_choice", "text", False),
    "Wav2Vec2ForCTC": ("ctc", "audio", False),
    "Wav2Vec2ForAudioXVector": ("audio_xvector", "text", False),
    "ASTForAudioClassification": ("audio_classification", "audio", False),
    "SwinForMaskedImageModeling": ("masked_image_modeling", "image", False),
    "Swin2SRForImageToImage": ("image_to_image", "image", False),
    "DPTForDepthEstimation": ("depth_estimation", "image", False),
}


_ARCH_CONFIGS = {
    "LlamaForCausalLM": "llama", "MixtralForCausalLM": "mixtral",
    "Qwen3_5ForCausalLM": "qwen3_5", "DeepseekV3ForCausalLM": "deepseek_v3",
    "GPT2LMHeadModel": "gpt2", "GPTNeoXForCausalLM": "gpt_neox",
    "MambaForCausalLM": "mamba", "CohereForCausalLM": "cohere",
    "BertForMaskedLM": "bert", "RobertaForMaskedLM": "roberta",
    "ModernBertForMaskedLM": "modernbert", "DistilBertForMaskedLM": "distilbert",
    "DebertaV2ForMaskedLM": "deberta-v2", "ElectraForPreTraining": "electra",
    "T5ForConditionalGeneration": "t5", "MarianMTModel": "marian",
    "WhisperForConditionalGeneration": "whisper",
    "LlavaForConditionalGeneration": "llava",
    "ViTForImageClassification": "vit", "DetrForObjectDetection": "detr",
    "BertForSequenceClassification": "bert", "Wav2Vec2ForCTC": "wav2vec2",
}


@pytest.mark.parametrize("arch", sorted(DOCUMENTED_ARCHS))
def test_documented_arch_resolves(monkeypatch, tmp_path, arch):
    """Each documented arch gets its task type and a real transformers class."""
    task_type, modality, generative = DOCUMENTED_ARCHS[arch]
    config = types.SimpleNamespace(
        architectures=[arch],
        model_type=_ARCH_CONFIGS.get(arch, "custom_family"),
        is_encoder_decoder=arch == "MarianMTModel",
    )
    monkeypatch.setattr(
        "app.core.task_resolver.AutoConfig.from_pretrained",
        staticmethod(lambda *a, **k: config),
    )

    info = TaskResolver.resolve(str(tmp_path))

    assert info["task_type"] == task_type, arch
    assert info["is_generative"] is generative, arch
    if arch in _ARCH_CONFIGS or "2seq" in arch or "vision" in arch.lower():
        assert info["input_modality"] == modality, arch

    # The router must hand back a class transformers can actually load with.
    model_class = TaskRouter.get_model_class(info["task_type"])
    assert hasattr(model_class, "from_pretrained")


def test_unknown_task_falls_back_to_auto_model():
    from transformers import AutoModel
    assert TaskRouter.get_model_class("some_new_vision_task") is AutoModel


def test_gguf_default_is_generative(monkeypatch):
    """No config.json at all (raw GGUF) must still be a runnable causal LM."""
    monkeypatch.setattr(
        "app.core.task_resolver.AutoConfig.from_pretrained",
        staticmethod(lambda *a, **k: (_ for _ in ()).throw(OSError("missing"))),
    )
    info = TaskResolver.resolve("model.gguf")
    assert info["task_type"] == "causal_lm" and info["is_generative"] is True


def _tiny_bert_masked_lm(path: Path) -> None:
    from tokenizers import Tokenizer, models, pre_tokenizers
    from transformers import PreTrainedTokenizerFast

    vocab = {w: i for i, w in enumerate(
        ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", "hello", "world", "the"])}
    tok = Tokenizer(models.WordLevel(vocab=vocab, unk_token="[UNK]"))
    tok.pre_tokenizer = pre_tokenizers.Whitespace()
    PreTrainedTokenizerFast(
        tokenizer_object=tok, unk_token="[UNK]", sep_token="[SEP]",
        cls_token="[CLS]", pad_token="[PAD]", mask_token="[MASK]",
    ).save_pretrained(path)
    AutoModelForMaskedLM.from_config(BertConfig(
        vocab_size=len(vocab), hidden_size=32, num_hidden_layers=1,
        num_attention_heads=2, intermediate_size=64, max_position_embeddings=64,
    )).save_pretrained(path, safe_serialization=True)


def test_masked_lm_runs_forward_and_reports_predictions(tmp_path):
    """A non-generative model loads, runs, and returns predictions (no raise)."""
    import asyncio

    _tiny_bert_masked_lm(tmp_path)

    engine = FullRAMEngine(str(tmp_path), {}, None)
    asyncio.run(engine.load())
    try:
        result = asyncio.run(engine.generate(
            input_data="the [MASK] is cold", max_tokens=4, temperature=0.0,
        ))
        assert result["task_type"] == "masked_lm"
        assert result["predictions"], "no predictions reported"
        assert result["finish_reason"] == "stop"
        assert result["output"], "chat clients need non-empty output text"
        assert int(result["metadata"]["tokens_generated"]) == 0
    finally:
        asyncio.run(engine.unload())
