#!/usr/bin/env python3
"""Lint a GamePlanner .game-wiki directory."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# The logic lives in gp.py. This file keeps the old command and import names.
try:
    from .gp import (
        ALLOWED_SEVERITIES,
        ALLOWED_STATUSES,
        INCIDENT_ID,
        REQUIRED_DIRS,
        REQUIRED_FILES,
        REQUIRED_INCIDENT_HEADINGS,
        check_wiki,
        lint_wiki,
        parse_frontmatter,
        use_utf8_output,
    )
except ImportError:
    # Run as a copied script: import gp.py next to this file without leaving __pycache__ behind.
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    from gp import (  # type: ignore[no-redef]
        ALLOWED_SEVERITIES,
        ALLOWED_STATUSES,
        INCIDENT_ID,
        REQUIRED_DIRS,
        REQUIRED_FILES,
        REQUIRED_INCIDENT_HEADINGS,
        check_wiki,
        lint_wiki,
        parse_frontmatter,
        use_utf8_output,
    )

__all__ = [
    "ALLOWED_SEVERITIES",
    "ALLOWED_STATUSES",
    "INCIDENT_ID",
    "REQUIRED_DIRS",
    "REQUIRED_FILES",
    "REQUIRED_INCIDENT_HEADINGS",
    "lint_wiki",
    "main",
    "parse_frontmatter",
]


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wiki_root", type=Path)
    args = parser.parse_args(argv)
    return check_wiki(args.wiki_root)


if __name__ == "__main__":
    sys.exit(main())
