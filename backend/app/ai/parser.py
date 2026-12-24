"""CommandParser interface and a temporary rule-based parser.

RuleParser only makes the end-to-end path executable. It knows a short list of patterns and will be
replaced by the LLM parser behind the same interface (backlog item B-09).
"""
from __future__ import annotations

import re
from typing import Protocol

from .resolvers import DEADLINE, name_forms, stem
from .schemas import ActionPlan, CreateTaskParams, PlannedAction

PRIORITY = {"urgent": r"urgent|срочно|шұғыл", "high": r"high priority|высокий приоритет|жоғары басымдық"}
FILLER = r"создай задачу|поручи|нужно|надо|должен|должна|please|create a task|тапсырмасын бер|для|for|а|and|и|және|to"
ACTION_WORDS = (r"подготов|сдела|провер|законч|исправ|обнов|прове[сд]|напи|отправ|fix|prepare|check|update|write|send|finish"
                r"|test|дайында|тексер|жаса|жаңарт|жібер")


class CommandParser(Protocol):
    def parse(self, transcript: str, member_names: list[str]) -> ActionPlan: ...


class RuleParser:
    def parse(self, transcript: str, member_names: list[str]) -> ActionPlan:
        actions = [a for part in self._split(transcript, member_names) if (a := self._action(part, member_names))]
        return ActionPlan(actions=actions, not_a_command=not actions)

    @staticmethod
    def _split(text: str, names: list[str]) -> list[str]:
        """Split at sentence ends and before each further member name."""
        first = {f for n in names for f in name_forms(n)}
        parts = []
        for sentence in re.split(r"(?<=[.!?;])\s+", text):
            start, seen = 0, False
            for m in re.finditer(r"\w+", sentence):
                if stem(m.group()) in first:
                    if seen:
                        parts.append(sentence[start:m.start()])
                        start = m.start()
                    seen = True
            parts.append(sentence[start:])
        return parts

    @staticmethod
    def _action(part: str, names: list[str]) -> PlannedAction | None:
        if part.rstrip().endswith("?") or not re.search(ACTION_WORDS, part, re.I):
            return None
        first = {f for n in names for f in name_forms(n)}
        words = re.findall(r"\w+", part)
        mention = next((w for w in words if stem(w) in first), None)
        if mention is None:  # "Поручи Марату ...": a name that is not a member is still reported, not dropped
            m = re.search(r"(?:поручи|assign)\s+(\w+)", part, re.I)
            mention = m.group(1) if m else None
        due = DEADLINE.search(part)
        priority = next((p for p, rx in PRIORITY.items() if re.search(rx, part, re.I)), "medium")
        title = part
        for rx in (re.escape(mention) if mention else None, re.escape(due.group()) if due else None, *PRIORITY.values()):
            if rx:
                title = re.sub(rf"\b(?:{rx})\b", " ", title, flags=re.I)
        title = re.sub(rf"\b(?:{FILLER})\b", " ", title, flags=re.I)
        title = re.sub(r"\s+", " ", re.sub(r"[,.:;!]", " ", title)).strip()
        if not title:
            return None
        return PlannedAction(params=CreateTaskParams(
            title=title[:1].upper() + title[1:], assignee_mention=mention,
            deadline_phrase=due.group() if due else None, priority=priority))
