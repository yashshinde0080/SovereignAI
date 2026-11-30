"""Task Router for Unified Execution"""
import asyncio
from typing import Any, Dict, Tuple, Type

import torch
import transformers


# Every task category TaskResolver can emit, mapped to the transformers
# AutoModel class that loads it. Irregular names are listed explicitly; the
# rest resolve through the naming convention
# ("image_classification" -> "AutoModelForImageClassification"), so a new
# category that follows the convention needs no entry here.
_CLASS_NAMES: Dict[str, Tuple[str, ...]] = {
    "causal_lm": ("AutoModelForCausalLM",),
    "seq2seq_lm": ("AutoModelForSeq2SeqLM",),
    "masked_lm": ("AutoModelForMaskedLM",),
    "pretraining": ("AutoModelForPreTraining",),
    "ctc": ("AutoModelForCTC",),
    "next_sentence": ("AutoModelForNextSentencePrediction",),
    "table_qa": ("AutoModelForTableQuestionAnswering",),
    "document_qa": ("AutoModelForDocumentQuestionAnswering",),
    "visual_qa": ("AutoModelForVisualQuestionAnswering",),
    "audio_xvector": ("AutoModelForAudioXVector",),
    "speech_seq2seq": ("AutoModelForSpeechSeq2Seq",),
    "text_encoding": ("AutoModelForTextEncoding", "AutoModel"),
    # transformers 5 renamed the vision-language auto class; 4.x keeps the old
    # name. First name present wins, AutoModel is the last resort.
    "vision2seq": (
        "AutoModelForImageTextToText",
        "AutoModelForVision2Seq",
        "AutoModel",
    ),
    "unknown": ("AutoModelForCausalLM", "AutoModel"),
}


class TaskRouter:
    """Routes loading and execution based on the detected task category.

    Generative tasks (causal_lm, seq2seq_lm) run ``model.generate``. Every
    other task runs one forward pass and is reported as predictions.
    """

    @classmethod
    def _candidate_names(cls, task_type: str) -> Tuple[str, ...]:
        if task_type in _CLASS_NAMES:
            return _CLASS_NAMES[task_type]
        conventional = "AutoModelFor" + "".join(
            part.capitalize() for part in task_type.split("_") if part
        )
        return (conventional, "AutoModel")

    @classmethod
    def get_model_class(cls, task_type: str) -> Type:
        """Get appropriate AutoModel* class for the task"""
        names = cls._candidate_names(task_type)
        for name in names:
            found = getattr(transformers, name, None)
            if found is not None:
                return found
        raise ValueError(
            f"Task type '{task_type}' has no matching transformers AutoModel "
            f"class (tried: {', '.join(names)})."
        )

    @staticmethod
    def _to_device(inputs, device):
        return {k: v.to(device) for k, v in inputs.items() if isinstance(v, torch.Tensor)}

    @classmethod
    async def execute(
        cls,
        model: Any,
        task_metadata: Dict[str, Any],
        inputs: Dict[str, Any],
        device: str,
    ) -> Dict[str, Any]:
        """Routes execution correctly. Receives processed inputs.

        Returns ``{"output": ..., "kind": "ids" | "forward"}`` — the engine
        shapes the result for its response.
        """
        is_generative = task_metadata.get("is_generative", False)

        def _run():
            gen_kwargs = inputs.pop("generation_kwargs", {})
            device_inputs = cls._to_device(inputs, device)
            with torch.no_grad():
                if is_generative:
                    return {"output": model.generate(**device_inputs, **gen_kwargs), "kind": "ids"}
                return {"output": model(**device_inputs), "kind": "forward"}

        return await asyncio.to_thread(_run)
