"""Latency probe: engine selection, load, TTFT, tok/s, peak RAM, parse/OCR.

Run from backend/:
  python -m benchmarks.latency_probe baseline
  python -m benchmarks.latency_probe dtype <fp16|bf16|fp32> <map|plain> [threads]
"""

import argparse
import asyncio
import gc
import io
import json
import os
import tempfile
import time
from pathlib import Path

import psutil
import torch

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "workspace" / "models" / "installed" / "Qwen-Qwen2.5-0.5B-Instruct"
PROMPT = "Explain in three short sentences why the sky is blue."
MAX_NEW = 64

PROC = psutil.Process()


def rss_gb() -> float:
    return PROC.memory_info().rss / (1024 ** 3)


def peak_gb() -> float:
    info = PROC.memory_info()
    return (getattr(info, "peak_wset", 0) or 0) / (1024 ** 3)


def chat_prompt(tokenizer) -> str:
    messages = [
        {"role": "system", "content": "You are a helpful assistant. Answer directly and concisely."},
        {"role": "user", "content": PROMPT},
    ]
    try:
        return tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
    except (TypeError, KeyError):
        return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


class _Req:
    max_tokens = MAX_NEW
    temperature = 0.0
    top_p = 1.0


def _docx_bytes(text: str) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_paragraph(text)
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def _pdf_bytes(text: str) -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=612, height=792)
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"),
        NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})
    })
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 14 Tf 72 720 Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def _image_bytes(text: str | None, fmt: str = "PNG") -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    image = Image.new("RGB", (900, 180), "white")
    draw = ImageDraw.Draw(image)
    if text:
        font = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 48)
        draw.text((30, 55), text, fill="black", font=font)
    else:
        draw.rectangle((40, 40, 400, 140), fill="navy")
        draw.ellipse((500, 30, 800, 150), fill="orange")
    out = io.BytesIO()
    image.save(out, format=fmt)
    return out.getvalue()


def _scanned_pdf_bytes(text: str) -> bytes:
    from PIL import Image

    image = Image.open(io.BytesIO(_image_bytes(text, "PNG"))).convert("RGB")
    out = io.BytesIO()
    image.save(out, format="PDF")
    return out.getvalue()


async def _measure_sse(engine, prompt: str) -> dict:
    from app.api.chat import stream_response

    start = time.perf_counter()
    first = None
    content = ""
    frames = 0
    async for frame in stream_response(
        engine, prompt, _Req(), None, None, "Qwen2.5-0.5B", {"max_tokens": MAX_NEW, "temperature": 0.0, "top_p": 1.0}
    ):
        if frame.startswith("data: ") and "[DONE]" not in frame:
            data = json.loads(frame[6:].strip())
            delta = data["choices"][0]["delta"].get("content", "")
            if delta and first is None:
                first = time.perf_counter() - start
            content += delta
            frames += 1
    total = time.perf_counter() - start
    return {
        "sse_ttft_s": round(first, 3) if first is not None else None,
        "sse_total_s": round(total, 3),
        "sse_frames": frames,
        "sse_content_len": len(content),
    }


async def _measure_files() -> dict:
    from app.files.service import process_upload
    from app.files.store import FileStore

    tmp = Path(tempfile.mkdtemp(prefix="latency-files-"))

    class _State:
        file_store = FileStore(db_path=tmp / "files.db", uploads_dir=tmp / "uploads")
        vector_store = None
        settings_service = None
        hardware_profile = {}
        model_manager = None
        active_engine = None
        active_model = None
        active_mode = None

    class _App:
        state = _State()

    samples = {
        "txt": ("secret.txt", b"The secret code is ZEBRA-7419-KILO.", "text/plain"),
        "docx": ("secret.docx", _docx_bytes("Secret: MANGO-2851-TANGO"), "application/octet-stream"),
        "pdf": ("secret.pdf", _pdf_bytes("Secret: OTTER-3690-LIMA"), "application/pdf"),
        "scan_pdf_ocr": ("scan.pdf", _scanned_pdf_bytes("BISON-6203-ECHO"), "application/pdf"),
        "png_ocr": ("secret.png", _image_bytes("TIGER-4402-NOVA", "PNG"), "image/png"),
    }
    results = {}
    for name, (filename, content, _mime) in samples.items():
        start = time.perf_counter()
        try:
            res = await process_upload(_App(), filename, content)
            repeat_start = time.perf_counter()
            repeat = await process_upload(_App(), filename, content)
            results[name] = {
                "seconds": round(time.perf_counter() - start, 3),
                "chars": res["chars"],
                "method": res["method"],
                "mode": res["mode"],
                "repeat_seconds": round(time.perf_counter() - repeat_start, 4),
                "cache_hit": repeat["file_id"] == res["file_id"],
            }
        except Exception as exc:
            results[name] = {"seconds": round(time.perf_counter() - start, 3), "error": str(exc)}
    return results


async def baseline() -> None:
    from app.core.engine_factory import EngineFactory
    from app.core.hardware_llmfit import detect_hardware

    metadata = json.loads((MODEL / "metadata.json").read_text(encoding="utf-8"))
    hardware = detect_hardware()
    factory = EngineFactory(hardware)
    engine = await factory.create_engine(str(MODEL), mode="auto", model_metadata=metadata)

    torch.cuda.empty_cache() if torch.cuda.is_available() else None
    gc.collect()
    rss_before = rss_gb()
    available_before = psutil.virtual_memory().available / (1024 ** 3)
    t0 = time.perf_counter()
    await engine.load()
    load_s = time.perf_counter() - t0
    rss_after_load = rss_gb()
    available_after = psutil.virtual_memory().available / (1024 ** 3)

    tokenizer = engine.tokenizer
    prompt = chat_prompt(tokenizer)
    prompt_tokens = len(tokenizer(prompt, return_tensors="pt").input_ids[0])
    dtype = str(next(engine.model.parameters()).dtype)
    first_param_device = str(next(engine.model.parameters()).device)

    nonstream = {}
    if hasattr(engine, "generate"):
        t0 = time.perf_counter()
        out = await engine.generate(prompt, max_tokens=MAX_NEW, temperature=0.0, top_p=1.0)
        elapsed = time.perf_counter() - t0
        text = out.get("output", "")
        completion = out.get("metadata", {}).get("tokens_generated")
        tokens = int(completion) if str(completion).isdigit() else len(tokenizer.encode(text))
        nonstream = {
            "seconds": round(elapsed, 3),
            "tokens": tokens,
            "tok_s": round(tokens / elapsed, 2) if elapsed else None,
            "reply_preview": text[:120],
        }

    stream_res = await _measure_sse(engine, prompt)
    if not stream_res["sse_content_len"]:
        # Fallback: measure raw engine stream
        t0 = time.perf_counter()
        first = None
        ntok = 0
        chunks = []
        async for chunk in engine.generate_stream(prompt, max_tokens=MAX_NEW, temperature=0.0, top_p=1.0):
            tok = chunk.get("token", "")
            if tok:
                if first is None:
                    first = time.perf_counter() - t0
                ntok += 1
                chunks.append(tok)
        total = time.perf_counter() - t0
        stream_res = {
            "engine_ttft_s": round(first, 3) if first is not None else None,
            "engine_total_s": round(total, 3),
            "engine_tokens": ntok,
            "engine_tok_s": round(ntok / total, 2) if total else None,
            "reply_preview": "".join(chunks)[:120],
        }

    result = {
        "model": MODEL.name,
        "engine": type(engine).__name__,
        "mode": engine.mode,
        "device": engine.device,
        "dtype": dtype,
        "param_device": first_param_device,
        "torch_version": torch.__version__,
        "torch_num_threads": torch.get_num_threads(),
        "cpu_logical": psutil.cpu_count(True),
        "threads_env": os.environ.get("OMP_NUM_THREADS"),
        "prompt_tokens": prompt_tokens,
        "load_s": round(load_s, 3),
        "rss_before_gb": round(rss_before, 3),
        "rss_after_load_gb": round(rss_after_load, 3),
        "rss_delta_gb": round(rss_after_load - rss_before, 3),
        "ram_available_before_gb": round(available_before, 3),
        "ram_available_after_gb": round(available_after, 3),
        "peak_process_gb": round(peak_gb(), 3),
        "nonstream": nonstream,
        "stream": stream_res,
    }

    await engine.unload()
    del engine
    gc.collect()

    result["files"] = await _measure_files()
    print(json.dumps(result, indent=2))


async def dtype_run(dtype_name: str, map_mode: str, threads: int | None) -> None:
    from transformers import AutoModelForCausalLM, AutoTokenizer

    if threads:
        torch.set_num_threads(threads)
    dtype = {"fp16": torch.float16, "bf16": torch.bfloat16, "fp32": torch.float32}[dtype_name]
    gc.collect()
    rss_before = rss_gb()
    t0 = time.perf_counter()
    kwargs = {"dtype": dtype, "low_cpu_mem_usage": True, "local_files_only": True}
    if map_mode == "map":
        kwargs["device_map"] = "cpu"
    model = AutoModelForCausalLM.from_pretrained(str(MODEL), **kwargs)
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL), local_files_only=True)
    if not tokenizer.pad_token:
        tokenizer.pad_token = tokenizer.eos_token
    load_s = time.perf_counter() - t0

    prompt = chat_prompt(tokenizer)
    inputs = tokenizer(prompt, return_tensors="pt")
    prompt_tokens = inputs.input_ids.shape[1]
    from transformers import TextIteratorStreamer
    from threading import Thread

    streamer = TextIteratorStreamer(tokenizer, skip_prompt=True, skip_special_tokens=True)
    gen_kwargs = {
        **inputs,
        "streamer": streamer,
        "max_new_tokens": MAX_NEW,
        "do_sample": False,
        "pad_token_id": tokenizer.eos_token_id,
    }
    err = []

    def _run():
        try:
            with torch.inference_mode():
                model.generate(**gen_kwargs)
        except Exception as exc:
            err.append(repr(exc))
            streamer.end()

    t0 = time.perf_counter()
    th = Thread(target=_run, daemon=True)
    th.start()
    first = None
    chunks = []
    for text in streamer:
        if text:
            if first is None:
                first = time.perf_counter() - t0
            chunks.append(text)
    th.join(timeout=5)
    total = time.perf_counter() - t0
    text = "".join(chunks)
    ntok = len(tokenizer.encode(text)) if text else 0
    print(json.dumps({
        "dtype": dtype_name,
        "device_map": map_mode,
        "threads": torch.get_num_threads(),
        "load_s": round(load_s, 3),
        "rss_delta_gb": round(rss_gb() - rss_before, 3),
        "peak_process_gb": round(peak_gb(), 3),
        "prompt_tokens": prompt_tokens,
        "ttft_s": round(first, 3) if first is not None else None,
        "total_s": round(total, 3),
        "tokens": ntok,
        "tok_s": round(ntok / total, 2) if total else None,
        "error": err[0] if err else None,
        "reply_preview": text[:120],
    }, indent=2))
    del model
    gc.collect()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("probe", choices=["baseline", "dtype"])
    parser.add_argument("dtype_name", nargs="?", default="fp16")
    parser.add_argument("map_mode", nargs="?", default="map")
    parser.add_argument("threads", nargs="?", type=int, default=None)
    args = parser.parse_args()
    if args.probe == "baseline":
        asyncio.run(baseline())
    else:
        asyncio.run(dtype_run(args.dtype_name, args.map_mode, args.threads))
