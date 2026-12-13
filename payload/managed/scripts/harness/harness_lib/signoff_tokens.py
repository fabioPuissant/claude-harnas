"""One-time sign-off tokens.

A token is issued only by the UserPromptSubmit hook when a HUMAN types
``/signoff-slice`` or ``/signoff-spec``. The harness consumes it when recording the
sign-off, so Claude cannot record a sign-off on its own initiative.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

from .config import Clock
from .model import HarnessError


@dataclass
class SignoffToken:
    feature: Optional[str]
    slice: Optional[int]
    by: str
    note: str
    session: str
    issued_at: str

    def matches(self, feature: str, slice_number: Optional[int]) -> bool:
        return (self.feature in (None, feature)) and self.slice == slice_number


class SignoffTokenStore:
    TTL = timedelta(hours=2)

    def __init__(self, state_dir: Path, clock: Clock) -> None:
        self._path = state_dir / "signoff-tokens.json"
        self._clock = clock

    def _load(self) -> list:
        if not self._path.exists():
            return []
        return [SignoffToken(**t) for t in json.loads(self._path.read_text())]

    def _store(self, tokens: list) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps([asdict(t) for t in tokens], indent=2))

    def _fresh(self, tokens: list) -> list:
        now = self._clock.now()
        return [t for t in tokens if now - datetime.fromisoformat(t.issued_at) < self.TTL]

    def issue(self, feature: Optional[str], slice_number: Optional[int], by: str, note: str, session: str) -> SignoffToken:
        token = SignoffToken(feature, slice_number, by, note, session, self._clock.iso())
        kept = [t for t in self._fresh(self._load()) if not (t.feature == feature and t.slice == slice_number)]
        self._store(kept + [token])
        return token

    def consume(self, feature: str, slice_number: Optional[int]) -> SignoffToken:
        tokens = self._fresh(self._load())
        for token in tokens:
            if token.matches(feature, slice_number):
                tokens.remove(token)
                self._store(tokens)
                return token
        what = f"slice {slice_number:02d}" if slice_number is not None else "the spec"
        command = f"/signoff-slice {slice_number}" if slice_number is not None else "/signoff-spec"
        raise HarnessError(
            f"No human sign-off token for {what} of '{feature}'. Sign-off must be given by "
            f"the human typing `{command} [note]` in the chat (tokens expire after 2h)."
        )
