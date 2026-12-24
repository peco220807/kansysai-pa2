from metrics import normalize, summarize
from prepare_data import PER_LANG, select


def row(**kw):
    base = dict(model="m", mode="hint", lang="kk", detected="", audio_s=5, time_s=1.0, reference="бір екі", hypothesis="бір екі")
    return {**base, **kw}


def test_normalize_keeps_kazakh_letters_and_drops_punctuation():
    assert normalize("Ертеңге дейін, Ёлка!") == "ертеңге дейін елка"


def test_perfect_result_is_accepted():
    r = summarize([row(), row(mode="auto", detected="kk")])[0]
    assert r["wer"] == 0 and r["accepted_as_fallback"] and r["checks"]["T4"]


def test_wer_is_corpus_level():
    rows = [row(reference="a", hypothesis="b"), row(reference="a b c d e f g h i", hypothesis="a b c d e f g h i")]
    assert summarize(rows)[0]["wer"] == 0.1


def test_slow_or_inaccurate_model_is_not_accepted():
    assert not summarize([row(time_s=3.5)])[0]["accepted_as_fallback"]
    assert not summarize([row(hypothesis="бір үш")])[0]["accepted_as_fallback"]


def test_selection_is_repeatable_and_has_no_repeated_sentence():
    tsv = "\n".join(f"{i // 2}\t{i}.wav\tX\tx\tx\t{16000 * 5}\tMALE" for i in range(100))
    a, warm = select(tsv)
    assert (a, warm) == select(tsv)
    ids = [x["sentence_id"] for x in a] + [warm["sentence_id"]]
    assert len(a) == PER_LANG and len(set(ids)) == PER_LANG + 1
