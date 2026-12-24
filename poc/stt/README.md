# PoC: self-hosted speech recognition with and without a GPU

Capstone Assignment 2, part D. Owner: Symbat Saparbay. Risks: R1 (Kazakh accuracy) and R2 (no GPU). Decision: ADR-1.

## 1. Technical questions

Added on 24 December, before the run in section 6: does the university model meet the same criteria?

Fixed on 23 December, before the first run:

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

Limits of the Whisper test: 20 recordings per language, read sentences instead of work commands, no mixed speech, one computer.

## 6. University model, 24 December 2026

`PA2_aitu_stt_colab.ipynb` runs `aitu-ai/stt-kk-ru-w2v` on the same 60 recordings with the same metrics. The model is private:
you need a Hugging Face account with access to it. The notebook asks for a Read token and for `poc60.zip`
(the recordings from `data/` as FLAC, with the manifest). It does not save the token.

Google Colab, Tesla T4, full precision, without the language model. CPU: 2 cores, first 10 recordings per language.
All recognised texts are in `results/aitu_stt_results.json`.

| Device | Language | n | WER | CER | Median time | WER without digits in the reference | Accepted |
|---|---|---|---|---|---|---|---|
| GPU | kk | 20 | 16.1 % | 6.8 % | 0.45 s | 8.1 % (n = 14) | no |
| GPU | ru | 20 | 11.5 % | 6.2 % | 0.32 s | 6.6 % (n = 16) | yes |
| GPU | en | 20 | 100.0 % | 99.2 % | 0.32 s | 100.0 % (n = 16) | no |
| CPU | kk | 10 | 16.1 % | 6.5 % | 11.88 s | 5.1 % (n = 7) | no |
| CPU | ru | 10 | 11.0 % | 5.7 % | 8.62 s | 7.6 % (n = 8) | no |
| CPU | en | 10 | 100.0 % | 98.6 % | 6.50 s | 100.0 % (n = 10) | no |

Kazakh is just above the 15 % limit. The model writes numbers as words, and the references have digits, so correct numbers count
as errors. English does not work. On a CPU the model is too slow.
