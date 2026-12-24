"""Text normalisation, metrics and pass/fail criteria for the STT PoC."""
from __future__ import annotations

import re
from statistics import median

import jiwer

WER_LIMIT = {"kk": 0.15, "ru": 0.15, "en": 0.20}
CER_LIMIT_KK = 0.10
TIME_LIMIT_S = 3.0
LANG_ID_LIMIT = 0.90


def normalize(text: str) -> str:
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def summarize(rows: list[dict]) -> list[dict]:
    """One line per model and language. WER and CER are corpus level: total errors / total reference length."""
    out = []
    for model in sorted({r["model"] for r in rows}):
        for lang in ("kk", "ru", "en"):
            hint = [r for r in rows if (r["model"], r["lang"], r["mode"]) == (model, lang, "hint")]
            auto = [r for r in rows if (r["model"], r["lang"], r["mode"]) == (model, lang, "auto")]
            if not hint:
                continue
            refs, hyps = [r["reference"] for r in hint], [r["hypothesis"] for r in hint]
            wer, cer = jiwer.wer(refs, hyps), jiwer.cer(refs, hyps)
            time_s = median(r["time_s"] for r in hint)
            lid = sum(r["detected"] == lang for r in auto) / len(auto) if auto else None
            checks = {"T1": wer <= WER_LIMIT[lang], "T3": time_s <= TIME_LIMIT_S}
            if lang == "kk":
                checks["T2"] = cer <= CER_LIMIT_KK
            if lid is not None:
                checks["T4"] = lid >= LANG_ID_LIMIT
            out.append({
                "model": model, "lang": lang, "n": len(hint),
                "wer": round(wer, 4), "cer": round(cer, 4),
                "median_audio_s": round(median(r["audio_s"] for r in hint), 2),
                "median_time_s": round(time_s, 2),
                "max_time_s": round(max(r["time_s"] for r in hint), 2),
                "lang_id_accuracy": lid, "checks": checks,
                "accepted_as_fallback": all(v for k, v in checks.items() if k != "T4"),
            })
    return out
