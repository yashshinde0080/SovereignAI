"""Image understanding: local vision model (FullRAM) or pytesseract OCR fallback."""

import asyncio
import io
import json
import logging
import os
from pathlib import Path

import psutil
from PIL import Image, UnidentifiedImageError

from app.config import settings
from app.files.extraction import ExtractionError, FileValidationError

logger = logging.getLogger(__name__)

VISION_PROMPT = (
    "Read all text in this image exactly as written. "
    "If the image has no readable text, briefly describe what the image shows."
)
# Qwen2.5-VL-3B-Instruct needs several GB; loading on a low-RAM box OOMs.
VISION_MIN_FREE_RAM_GB = 6.0
MAX_IMAGE_PIXELS = 40_000_000
MAX_IMAGE_DIMENSION = 10_000


def find_vision_model() -> Path | None:
    """Find an installed local vision model (Qwen2.5-VL preferred)."""
    override = os.environ.get("SOVEREIGN_VISION_MODEL")
    if override and Path(override).exists():
        return Path(override)
    root = settings.models_dir / "installed"
    if not root.exists():
        return None
    candidates: list[tuple[int, str, Path]] = []
    for folder in sorted(root.iterdir()):
        if not folder.is_dir():
            continue
        try:
            cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        model_type = str(cfg.get("model_type", "")).lower()
        architectures = " ".join(str(a) for a in cfg.get("architectures", [])).lower()
        looks_vision = any(
            marker in model_type or marker in architectures
            for marker in (
                "qwen2_5_vl", "qwen2.5-vl", "qwen2_vl", "qwen2-vl",
                "qwen_vl", "qwen-vl", "llava", "vision2seq",
                "vlforconditionalgeneration",
            )
        )
        if not looks_vision:
            continue
        name = folder.name.lower()
        preferred = "qwen2.5-vl-3b" in name or "qwen2_5_vl_3b" in name or "qwen2.5-vl" in name
        candidates.append((0 if preferred else 1, folder.name, folder))
    if not candidates:
        return None
    return sorted(candidates)[0][2]


def _dir_size_gb(path: Path) -> float:
    total = 0
    try:
        for entry in path.rglob("*"):
            if entry.is_file():
                total += entry.stat().st_size
    except OSError:
        pass
    return total / (1024 ** 3)


def vision_memory_gb(model_path: Path) -> float:
    """Rough free-RAM needed to load a vision model through FullRAM."""
    return max(VISION_MIN_FREE_RAM_GB, _dir_size_gb(model_path) * 2.0 + 1.0)


async def analyze_with_vision(app, model_path: Path, image: Image.Image, prompt: str = VISION_PROMPT) -> str:
    """Read an image with the local vision model through FullRAM.

    Only one local model is loaded at a time: the active engine is unloaded
    before the vision model loads, and the previous model is restored after.
    """
    from app.core.task_resolver import TaskResolver
    from app.engines.fullram.executor import FullRAMEngine

    state = getattr(app, "state", None)
    manager = getattr(state, "model_manager", None)
    lock = getattr(manager, "_load_lock", None) or asyncio.Lock()

    prev_engine = getattr(state, "active_engine", None)
    prev_model = getattr(state, "active_model", None)
    prev_mode = getattr(state, "active_mode", None)
    same_model = False
    if prev_engine is not None:
        prev_path = str(getattr(prev_engine, "model_path", "") or "")
        try:
            same_model = Path(prev_path).resolve() == Path(model_path).resolve()
        except OSError:
            same_model = False
    if same_model and getattr(prev_engine, "task_metadata", {}).get("supports_vision"):
        result = await prev_engine.generate(
            {"prompt": prompt, "images": [image]},
            max_tokens=256, temperature=0.0, top_p=1.0,
        )
        return (result.get("output") or "").strip()

    did_swap = False
    failure: Exception | None = None
    output = ""
    async with lock:
        if prev_engine is not None and state is not None:
            try:
                await prev_engine.unload()
            except Exception as exc:
                logger.warning("Vision: failed to unload active engine: %s", exc)
            state.active_engine = None
            state.active_model = None
            state.active_mode = None
            did_swap = True

        metadata = TaskResolver.resolve(str(model_path))
        if not metadata.get("supports_vision"):
            metadata = {**metadata, "task_type": "vision2seq", "input_modality": "multimodal",
                        "multimodal_input": True, "is_generative": True, "supports_vision": True}
        hardware = getattr(state, "hardware_profile", {}) if state is not None else {}
        engine = FullRAMEngine(str(model_path), hardware, None, task_metadata=metadata)
        try:
            await engine.load()
            result = await engine.generate(
                {"prompt": prompt, "images": [image]},
                max_tokens=256, temperature=0.0, top_p=1.0,
            )
            output = (result.get("output") or "").strip()
        except Exception as exc:
            failure = exc
        finally:
            try:
                await engine.unload()
            except Exception as exc:
                logger.warning("Vision: failed to unload vision engine: %s", exc)

    if did_swap and prev_model and state is not None and manager is not None:
        try:
            restore_mode = prev_mode if prev_mode in ("auto", "fullram", "layerstream", "cloud") else "auto"
            await manager.load_model(prev_model, mode=restore_mode)
        except Exception as exc:
            logger.error("Vision: could not restore previous model %s: %s", prev_model, exc)

    if failure is not None:
        raise failure
    return output


def _validate_image(content: bytes, suffix: str, filename: str) -> Image.Image:
    try:
        image = Image.open(io.BytesIO(content))
        image.verify()
        image = Image.open(io.BytesIO(content))
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise FileValidationError(f"Image file '{filename}' is malformed or unsupported") from exc
    expected = "JPEG" if suffix in (".jpg", ".jpeg") else "PNG"
    if image.format != expected:
        raise FileValidationError(f"Image content does not match the {suffix} extension")
    width, height = image.size
    if width > MAX_IMAGE_DIMENSION or height > MAX_IMAGE_DIMENSION or width * height > MAX_IMAGE_PIXELS:
        raise FileValidationError("Image dimensions exceed the 10000px / 40 megapixel limit")
    return image.convert("RGB")


def _configure_tesseract(pytesseract) -> None:
    """Use PATH tesseract, else the bundled portable copy inside workspace/tools."""
    import shutil

	# ponytail: two lookup paths; add OS install dirs if a platform needs them.
    if shutil.which("tesseract"):
        return
    wrapper = getattr(pytesseract, "pytesseract", None)
    if wrapper is None:
        return
    program_files = Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    local_app_data = Path(os.environ.get("LOCALAPPDATA", ""))
    for candidate in (
        settings.workspace_dir / "tools" / "Tesseract-OCR" / "tesseract.exe",
        settings.workspace_dir / "tools" / "Tesseract-OCR" / "tesseract",
        program_files / "Tesseract-OCR" / "tesseract.exe",
        local_app_data / "Programs" / "Tesseract-OCR" / "tesseract.exe",
    ):
        if candidate.is_file():
            wrapper.tesseract_cmd = str(candidate)
            return


def _ocr_image(image: Image.Image) -> str:
    try:
        import pytesseract
    except ImportError as exc:
        raise RuntimeError("pytesseract is not installed") from exc
    _configure_tesseract(pytesseract)
    try:
        return (pytesseract.image_to_string(image, timeout=20) or "").strip()
    except Exception as exc:
        message = str(exc)
        if exc.__class__.__name__ == "TesseractNotFoundError" or "tesseract is not installed" in message.lower():
            raise RuntimeError("the Tesseract OCR executable is not installed") from exc
        raise RuntimeError(message) from exc


async def extract_image_text(content: bytes, suffix: str, app, filename: str) -> dict:
    """Extract image text: vision model first, OCR fallback (text only)."""
    image = _validate_image(content, suffix, filename)
    reasons: list[str] = []

    vision_model = find_vision_model()
    if vision_model is not None:
        available_gb = psutil.virtual_memory().available / (1024 ** 3)
        required_gb = vision_memory_gb(vision_model)
        if available_gb >= required_gb:
            try:
                text = await analyze_with_vision(app, vision_model, image)
                if text:
                    return {"text": text, "method": "vision", "warning": None}
                reasons.append("the vision model returned no text")
            except Exception as exc:
                logger.warning("Vision image analysis failed, trying OCR: %s", exc)
                reasons.append(f"vision model failed: {exc}")
        else:
            reasons.append(
                f"not enough free RAM for the vision model ({available_gb:.1f}GB free, needs ~{required_gb:.1f}GB)"
            )
    else:
        reasons.append("no local vision model is installed")

    try:
        text = await asyncio.to_thread(_ocr_image, image)
    except Exception as exc:
        reasons.append(f"OCR unavailable: {exc}")
        raise ExtractionError(
            f"Could not read image '{filename}': " + "; ".join(reasons) + ". "
            "Install the Tesseract OCR executable (pytesseract) or install "
            "Qwen2.5-VL-3B-Instruct for vision."
        ) from exc

    if not text:
        reasons.append("OCR found no text in the image")
        raise ExtractionError(f"No text could be extracted from image '{filename}': " + "; ".join(reasons) + ".")

    return {
        "text": text,
        "method": "ocr",
        "warning": "Text only: the image was read with OCR. Visual content was not described.",
    }
