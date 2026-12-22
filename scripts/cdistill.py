#!/usr/bin/env python3
"""Portable entry point for the capability-distillation CLI (stdlib only)."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capdist.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
