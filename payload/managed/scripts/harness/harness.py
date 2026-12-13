#!/usr/bin/env python3
"""Entry point: python3 scripts/harness/harness.py <command> --help"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from harness_lib.cli import CommandLine  # noqa: E402

if __name__ == "__main__":
    sys.exit(CommandLine().run())
