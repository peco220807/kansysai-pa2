"""Select 20 test recordings per language from the FLEURS archives and write data/manifest.csv."""
from __future__ import annotations

import argparse
import csv
import random
import tarfile
from pathlib import Path

HERE = Path(__file__).parent
FOLDERS = {"kk": "kk_kz", "ru": "ru_ru", "en": "en_us"}
SEED, PER_LANG, MIN_S, MAX_S, RATE = 2026, 20, 3.0, 15.0, 16000


def select(tsv: str) -> tuple[list[dict], dict]:
    """20 recordings with different sentences, plus one extra recording for warm-up."""
    items = []
    for line in tsv.splitlines():
        sid, wav, raw, text, _chars, samples, _gender = line.split("\t")
        if MIN_S <= int(samples) / RATE <= MAX_S:
            items.append({"sentence_id": sid, "file": wav, "reference": text})
    items.sort(key=lambda x: x["file"])
    random.Random(SEED).shuffle(items)
    chosen, seen = [], set()
    for item in items:
        if item["sentence_id"] not in seen:
            seen.add(item["sentence_id"])
            chosen.append(item)
        if len(chosen) == PER_LANG + 1:
            break
    return chosen[:PER_LANG], chosen[PER_LANG]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--archives", type=Path, required=True)
    args = ap.parse_args()
    rows = []
    for lang, folder in FOLDERS.items():
        with tarfile.open(args.archives / f"{folder}.tar.gz") as tar:
            members = {m.name: m for m in tar if m.isfile() and "test" in m.name}
            tsv_name = next(n for n in members if n.endswith("test.tsv"))
            picked, warm = select(tar.extractfile(members[tsv_name]).read().decode("utf-8"))
            for item, role in [(p, "test") for p in picked] + [(warm, "warmup")]:
                name = next(n for n in members if n.endswith("/test/" + item["file"]))
                target = HERE / "data" / lang / Path(item["file"]).name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(tar.extractfile(members[name]).read())
                rows.append({"lang": lang, "role": role, **item})
        print(lang, "done")
    with open(HERE / "data" / "manifest.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["lang", "role", "sentence_id", "file", "reference"])
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    main()
