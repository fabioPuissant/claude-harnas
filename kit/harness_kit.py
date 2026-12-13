#!/usr/bin/env python3
"""Entry point of the claude-harness installer. Usually called through ./install."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from kit_lib.cli import CommandLine  # noqa: E402

if __name__ == "__main__":
    sys.exit(CommandLine().run())
