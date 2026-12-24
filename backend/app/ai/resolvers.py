"""Turn mentions into IDs and dates. No match or several matches give a question, never a guess."""
from __future__ import annotations

import re
from datetime import datetime, time, timedelta

WEEKDAYS = [
    ("monday", "понедельник", "дүйсенбі"), ("tuesday", "вторник", "сейсенбі"), ("wednesday", "сред", "сәрсенбі"),
    ("thursday", "четверг", "бейсенбі"), ("friday", "пятниц", "жұма"), ("saturday", "суббот", "сенбі"),
    ("sunday", "воскресень", "жексенбі")]
RELATIVE = [(2, r"послезавтра|day after tomorrow|бүрсігүні"), (1, r"завтра|tomorrow|ертең"), (0, r"сегодня|today|бүгін")]
_day = "|".join(n for names in WEEKDAYS for n in names)
_rel = "|".join(rx for _, rx in RELATIVE)
DEADLINE = re.compile(
    rf"\b(?:(?:до|by|until|on|в|к)\s+)?(?:{_day}|{_rel})\w*(?:\s+дейін)?|"
    r"\b(?:на\s+)?следующей неделе|\bnext week|\bкелесі аптада", re.I)

_LATIN = {"а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh", "з": "z",
          "и": "i", "й": "i", "к": "k", "қ": "k", "л": "l", "м": "m", "н": "n", "ң": "n", "о": "o", "ө": "o", "п": "p",
          "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u", "ү": "u", "ф": "f", "х": "h", "һ": "h", "ц": "ts",
          "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "y", "і": "i", "ь": "", "э": "e", "ю": "iu", "я": "ia"}
_ENDINGS = ("га", "ға", "ге", "ка", "қа", "ке", "на", "не", "ның", "нің", "дың", "дің", "ды", "ді", "ны", "ні")


def fold(word: str) -> str:
    """Latin spelling, so that Данияр and Daniyar compare equal."""
    text = "".join(_LATIN.get(c, c) for c in word.lower())
    return re.sub(r"(.)\1+", r"\1", text.replace("iya", "ia").replace("y", "i"))


def stem(word: str) -> str:
    """Remove a Kazakh case ending or a final vowel (Даниярға, Данияру, Данияра -> daniiar)."""
    w = word.lower()
    for ending in _ENDINGS:
        if w.endswith(ending) and len(w) - len(ending) >= 3:
            return fold(w[: -len(ending)]).rstrip("aeiou")
    return fold(w).rstrip("aeiou")


def name_forms(full_name: str) -> set[str]:
    return {stem(full_name.split()[0])}


def resolve_member(mention: str, members: dict[str, str]) -> list[str]:
    """IDs of all members whose first name matches. members: id -> full name."""
    return [uid for uid, name in members.items() if stem(mention) in name_forms(name)]


def resolve_deadline(phrase: str, transcript: str, now: datetime) -> datetime | None:
    """End of the working day (18:00) in the user's time zone, or None if the phrase is vague or was not said."""
    text = phrase.lower()
    if text not in transcript.lower():
        return None
    days = next((d for d, rx in RELATIVE if re.search(rx, text)), None)
    if days is None:
        # Longer names first: "дүйсенбі" and "жексенбі" both contain "сенбі".
        names = sorted(((n, i) for i, ns in enumerate(WEEKDAYS) for n in ns), key=lambda x: -len(x[0]))
        target = next((i for n, i in names if n in text), None)
        if target is None:
            return None
        days = (target - now.weekday()) % 7 or 7
    return datetime.combine(now.date() + timedelta(days=days), time(18), tzinfo=now.tzinfo)
