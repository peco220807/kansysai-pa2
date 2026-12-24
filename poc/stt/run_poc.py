"""Run base Whisper models on the fixed recordings and check criteria T1-T4 from README.md."""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path

import sherpa_onnx
import soundfile as sf

from metrics import normalize, summarize

HERE = Path(__file__).parent
MODELS = {"turbo": "sherpa-onnx-whisper-turbo", "small": "sherpa-onnx-whisper-small"}


def build(models_dir: Path, model: str, language: str, threads: int):
    d = models_dir / MODELS[model]
    return sherpa_onnx.OfflineRecognizer.from_whisper(
        encoder=str(d / f"{model}-encoder.int8.onnx"), decoder=str(d / f"{model}-decoder.int8.onnx"),
        tokens=str(d / f"{model}-tokens.txt"), language=language, task="transcribe", num_threads=threads)


def recognize(rec, path: Path):
    audio, rate = sf.read(path, dtype="float32")
    start = time.perf_counter()
    stream = rec.create_stream()
    # sherpa-onnx stops at 6 tokens per second by default, which cuts Kazakh text (it needs many more tokens
    # per word). Whisper's own limit of 224 tokens per segment still applies.
    stream.set_option("max_tokens_per_second", "75")
    stream.accept_waveform(rate, audio)
    rec.decode_stream(stream)
    return stream.result, time.perf_counter() - start, len(audio) / rate


def cpu_name() -> str:
    try:
        text = Path("/proc/cpuinfo").read_text()
        return next(line.split(":")[1].strip() for line in text.splitlines() if line.startswith("model name"))
    except (OSError, StopIteration):
        return platform.processor() or platform.machine()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models-dir", type=Path, required=True)
    ap.add_argument("--models", nargs="+", default=list(MODELS), choices=list(MODELS))
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()

    manifest = list(csv.DictReader(open(HERE / "data" / "manifest.csv", encoding="utf-8")))
    rows = []
    for model in args.models:
        for lang in ("kk", "ru", "en"):
            items = [m for m in manifest if m["lang"] == lang]
            warm = next(m for m in items if m["role"] == "warmup")
            for mode in ("hint", "auto"):
                rec = build(args.models_dir, model, lang if mode == "hint" else "", args.threads)
                recognize(rec, HERE / "data" / lang / warm["file"])
                for m in (m for m in items if m["role"] == "test"):
                    result, secs, audio_s = recognize(rec, HERE / "data" / lang / m["file"])
                    rows.append({
                        "model": model, "mode": mode, "lang": lang, "file": m["file"],
                        "detected": result.lang.strip("<|>") if mode == "auto" else "",
                        "audio_s": round(audio_s, 2), "time_s": round(secs, 3),
                        "reference": normalize(m["reference"]), "hypothesis": normalize(result.text)})
                del rec
                print(model, lang, mode, "done", flush=True)

    out = HERE / "results"
    out.mkdir(exist_ok=True)
    with open(out / "stt_poc_rows.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {
        "run_at": datetime.now().isoformat(timespec="seconds"), "cpu": cpu_name(), "cores": os.cpu_count(),
        "threads": args.threads, "python": platform.python_version(), "sherpa_onnx": sherpa_onnx.__version__,
        "results": summarize(rows)}
    (out / "stt_poc_summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    for r in summary["results"]:
        print(r)


if __name__ == "__main__":
    main()
