"""Acceptance criteria — the spec's definition of done, approved point by point by the human.

The criteria live in the ``Acceptance criteria`` section of ``spec.md`` as table rows
``| AC-n | <observable behaviour when done> | <slice> |``. They describe only how the product
behaves when the spec is done; the mandatory gates (tests, evaluation, human reviews) are
enforced by the harness and are not repeated there.

Approval stores a digest of the criteria (id + wording). If the criteria change afterwards,
no slice starts until the human approves them again.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass(frozen=True)
class AcceptanceCriterion:
    id: str
    text: str
    slice: Optional[int]


class AcceptanceCriteria:
    HEADING = re.compile(r"^#{2,3}\s+(?:\d+\.\s*)?Acceptance criteria\b.*$", re.I | re.M)
    NEXT_HEADING = re.compile(r"^#{1,2}\s", re.M)
    ROW = re.compile(r"^\|\s*(AC-\d+)\s*\|(.*)\|\s*$")

    def __init__(self, items: list) -> None:
        self.items = items

    @classmethod
    def from_spec(cls, spec_md: Path) -> "AcceptanceCriteria":
        return cls.parse(spec_md.read_text() if spec_md.exists() else "")

    @classmethod
    def parse(cls, text: str) -> "AcceptanceCriteria":
        heading = cls.HEADING.search(text)
        if not heading:
            return cls([])
        rest = text[heading.end():]
        stop = cls.NEXT_HEADING.search(rest)
        section = rest[:stop.start()] if stop else rest
        items = []
        for line in section.splitlines():
            match = cls.ROW.match(line.strip())
            if not match:
                continue
            cells = [c.strip() for c in match.group(2).split("|")]
            text_cell = cells[0] if cells else ""
            slice_cell = cells[1] if len(cells) > 1 else ""
            digits = re.sub(r"\D", "", slice_cell)
            items.append(AcceptanceCriterion(match.group(1), text_cell, int(digits) if digits else None))
        return cls(items)

    @property
    def ids(self) -> list:
        return [c.id for c in self.items]

    def digest(self) -> str:
        normalized = "\n".join(f"{c.id}::{' '.join(c.text.split())}" for c in self.items)
        return hashlib.sha256(normalized.encode()).hexdigest()[:16]

    def problems(self, slice_numbers: list) -> list:
        """What must be fixed before the human can approve the criteria."""
        found = []
        if not self.items:
            return ["the spec has no acceptance criteria (rows `| AC-n | behaviour | slice |` "
                    "in the Acceptance criteria section)"]
        seen = set()
        for c in self.items:
            if c.id in seen:
                found.append(f"{c.id} appears twice")
            seen.add(c.id)
            if not c.text:
                found.append(f"{c.id} has no wording")
            if c.slice is None:
                found.append(f"{c.id} is not assigned to a slice")
            elif c.slice not in slice_numbers:
                found.append(f"{c.id} is assigned to slice {c.slice:02d}, which does not exist")
        return found
