# PoC: self-hosted speech recognition without a GPU

Capstone Assignment 2, part D. Owner: Symbat Saparbay. Risks: R1 (Kazakh accuracy) and R2 (no GPU). Decision: ADR-1.

## 1. Technical question (fixed before the run)

If the university GPU is not available, can base Whisper running on a CPU replace `aitu-ai/stt-kk-ru-w2v`
and still meet the PA1 targets for Kazakh, Russian and English?

## 2. Success criteria (fixed before the run)

| ID | Criterion | Threshold | Source |
|---|---|---|---|
| T1 | Corpus WER per language, language hint given | kk, ru <= 15 %; en <= 20 % | SC-6 |
| T2 | Corpus CER for Kazakh, language hint given | <= 10 % | SC-6 |
| T3 | Median recognition time per recording | <= 3.0 s (the STT share of the 5 s preview budget) | SC-5 |
| T4 | Language detected correctly without a hint | >= 90 % per language | BE-03 routing |

A model is accepted as a fallback for a language only if T1 (and T2 for Kazakh) and T3 pass for it.

## 3. Method and data

* Models: Whisper `large-v3-turbo` and `small`, int8 ONNX exports, run with sherpa-onnx, greedy decoding, 4 CPU threads.
* Data: Google FLEURS (CC-BY-4.0), **test** split, `kk_kz`, `ru_ru`, `en_us`; 20 recordings per language, chosen with
  a fixed seed (2026) among recordings of 3 to 15 s, one per sentence, before any model was run.
  The list is in `data/manifest.csv`. Nothing was tuned on these recordings.
* Text is normalised in the same way for reference and hypothesis: lower case, `ё` to `е`, no punctuation.
* The model is loaded and warmed up on one extra recording before timing starts.

## 4. Reproduce

```bash
pip install -r requirements.txt
python run_poc.py --models-dir <folder with the unpacked sherpa-onnx whisper models>
pytest -q
```

The 63 selected recordings are in `data/` (FLEURS, Google, CC-BY-4.0). To repeat the selection from the full archives
(about 7 GB): `python prepare_data.py --archives <folder>`. Archives: `https://storage.googleapis.com/xtreme_translations/FLEURS102/<kk_kz|ru_ru|en_us>.tar.gz`
Models: `https://github.com/k2-fsa/sherpa-onnx/releases/tag/asr-models`
(`sherpa-onnx-whisper-turbo.tar.bz2`, `sherpa-onnx-whisper-small.tar.bz2`)

Every hypothesis is saved in `results/stt_poc_rows.csv`; the summary is in `results/stt_poc_summary.json`.

## 5. Results, 23 December 2026

4-core Intel Xeon 2.30 GHz without a GPU, Python 3.13, sherpa-onnx 2.0.4.

| Model | Language | WER | CER | Median audio | Median time | Language detected | Accepted |
|---|---|---|---|---|---|---|---|
| small | kk | 75.9 % | 23.1 % | 12.33 s | 8.82 s | 55 % | no |
| small | ru | 13.8 % | 3.7 % | 10.29 s | 4.02 s | 100 % | no |
| small | en | 5.5 % | 1.8 % | 8.5 s | 2.42 s | 100 % | yes |
| turbo | kk | 27.8 % | 8.5 % | 12.33 s | 5.23 s | 100 % | no |
| turbo | ru | 4.0 % | 1.0 % | 10.29 s | 3.34 s | 100 % | no |
| turbo | en | 4.8 % | 1.7 % | 8.5 s | 2.64 s | 100 % | yes |

Only English passes. Russian is accurate, but the time is above 3 s. Kazakh fails in accuracy and time.

The first trial was stopped: sherpa-onnx cuts text after 6 tokens per second by default, and Kazakh needs more. The limit
was raised in `run_poc.py`, and the full run was started again. Criteria and recordings did not change.

Limits: 20 recordings per language, read sentences instead of work commands, no mixed speech, one computer.
The university model was not run, because it is private and needs a GPU.
