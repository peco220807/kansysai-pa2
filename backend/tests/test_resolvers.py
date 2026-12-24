from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.ai.resolvers import resolve_deadline, resolve_member

NOW = datetime(2026, 12, 23, 10, tzinfo=ZoneInfo("Asia/Almaty"))  # Wednesday
MEMBERS = {"1": "Данияр Омаров", "2": "Али Сейтов", "3": "Дана Ахметова", "4": "Дана Серікқызы"}


@pytest.mark.parametrize("phrase, day", [
    ("до завтра", 24), ("послезавтра", 25), ("today", 23), ("by Friday", 25), ("до пятницы", 25), ("до среды", 30),
    ("ертеңге дейін", 24), ("жұмаға дейін", 25), ("дүйсенбіге дейін", 28), ("сенбіге дейін", 26), ("жексенбіге дейін", 27)])
def test_deadline(phrase, day):
    due = resolve_deadline(phrase, f"text {phrase}", NOW)
    assert (due.day, due.hour) == (day, 18)


def test_vague_or_unsaid_deadline_is_not_resolved():
    assert resolve_deadline("на следующей неделе", "сделать на следующей неделе", NOW) is None
    assert resolve_deadline("до пятницы", "сделать отчёт", NOW) is None


@pytest.mark.parametrize("mention, ids", [
    ("Данияр", ["1"]), ("Даниярға", ["1"]), ("Данияру", ["1"]), ("Daniyar", ["1"]), ("Али", ["2"]), ("Ali", ["2"]),
    ("Дана", ["3", "4"]), ("Марат", [])])
def test_member(mention, ids):
    assert resolve_member(mention, MEMBERS) == ids
