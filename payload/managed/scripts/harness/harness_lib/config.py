"""Harness configuration and infrastructure services (clock, identity)."""
from __future__ import annotations

import json
import os
import pwd
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class Clock:
    """Source of time. Injected so tests can freeze it."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc).astimezone()

    def iso(self) -> str:
        return self.now().isoformat(timespec="seconds")

    def stamp(self) -> str:
        return self.now().strftime("%Y%m%d-%H%M%S")


class HumanIdentity:
    """Who is at the keyboard (used for sign-offs)."""

    @staticmethod
    def current() -> str:
        try:
            entry = pwd.getpwuid(os.getuid())
            full = (entry.pw_gecos or "").split(",")[0].strip()
            return full or entry.pw_name
        except Exception:  # pragma: no cover - platform specific
            return os.environ.get("USER", "unknown")


class TestCommandDetector:
    """Guesses the project's full test command from its build files."""

    RULES = (
        ("Package.swift", "swift test"),
        ("package.json", "npm test --silent"),
        ("pyproject.toml", "python3 -m pytest -q"),
        ("Cargo.toml", "cargo test"),
        ("go.mod", "go test ./..."),
    )

    def __init__(self, root: Path) -> None:
        self._root = root

    def detect(self) -> Optional[str]:
        for marker, command in self.RULES:
            if (self._root / marker).exists():
                return command
        return None


@dataclass(frozen=True)
class HarnessConfig:
    root: Path
    test_command: Optional[str]
    test_timeout_seconds: int
    test_globs: tuple
    harness_paths: tuple
    fingerprint_exclude: tuple
    base_branch: str = "main"

    CONFIG_FILE = ".claude/harness.json"

    DEFAULTS = {
        "test_command": None,
        "test_timeout_seconds": 1800,
        "base_branch": "main",
        "test_globs": [
            "Tests/*", "tests/*", "test/*", "*Tests/*",
            "*Tests.swift", "*Test.swift", "test_*.py", "*_test.py",
            "*.test.*", "*.spec.*", "*_test.go",
        ],
        "harness_paths": [
            "_spec", "_docs", ".claude", "scripts/harness",
            "CLAUDE.md", "README.md", ".gitignore", ".mcp.json",
        ],
        "fingerprint_exclude": [
            ".git", ".build", ".swiftpm", "build", "DerivedData", "node_modules",
            "__pycache__", ".pytest_cache", ".venv", "dist", ".DS_Store",
        ],
    }

    @classmethod
    def load(cls, root: Path) -> "HarnessConfig":
        root = Path(root).resolve()
        data = dict(cls.DEFAULTS)
        path = root / cls.CONFIG_FILE
        if path.exists():
            data.update(json.loads(path.read_text()))
        return cls(
            root=root,
            test_command=data["test_command"],
            test_timeout_seconds=int(data["test_timeout_seconds"]),
            test_globs=tuple(data["test_globs"]),
            harness_paths=tuple(data["harness_paths"]),
            fingerprint_exclude=tuple(data["fingerprint_exclude"]),
            base_branch=data["base_branch"],
        )

    @staticmethod
    def find_root(start: Optional[Path] = None) -> Path:
        env = os.environ.get("CLAUDE_PROJECT_DIR")
        if env:
            return Path(env).resolve()
        here = (start or Path(__file__)).resolve()
        for candidate in [here, *here.parents]:
            if (candidate / "_spec").is_dir() and (candidate / "CLAUDE.md").exists():
                return candidate
        return Path.cwd().resolve()

    # ---- derived locations ---------------------------------------------------
    @property
    def spec_root(self) -> Path:
        return self.root / "_spec"

    @property
    def templates_dir(self) -> Path:
        return self.spec_root / "_templates"

    @property
    def state_dir(self) -> Path:
        return self.root / ".claude" / "harness-state"

    def resolved_test_command(self) -> Optional[str]:
        return self.test_command or TestCommandDetector(self.root).detect()

    def is_harness_path(self, relative: str) -> bool:
        return any(
            relative == p or relative.startswith(p.rstrip("/") + "/")
            for p in self.harness_paths
        )
