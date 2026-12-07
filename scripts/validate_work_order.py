#!/usr/bin/env python3
"""Validate a GamePlanner Work Order JSON file without jsonschema."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# The logic lives in gp.py. This file keeps the old command and import names.
try:
    from .gp import (
        RISK_TIERS,
        WORK_ORDER_ID,
        check_work_order_file,
        nonempty_string,
        nonempty_string_list,
        use_utf8_output,
        validate_work_order,
    )
except ImportError:
    # Run as a copied script: import gp.py next to this file without leaving __pycache__ behind.
    sys.dont_write_bytecode = True
    _HERE = str(Path(__file__).resolve().parent)
    if _HERE not in sys.path:
        sys.path.insert(0, _HERE)
    from gp import (  # type: ignore[no-redef]
        RISK_TIERS,
        WORK_ORDER_ID,
        check_work_order_file,
        nonempty_string,
        nonempty_string_list,
        use_utf8_output,
        validate_work_order,
    )

__all__ = [
    "RISK_TIERS",
    "WORK_ORDER_ID",
    "main",
    "nonempty_string",
    "nonempty_string_list",
    "validate_work_order",
]


def main(argv: list[str] | None = None) -> int:
    use_utf8_output()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    return check_work_order_file(args.path)


if __name__ == "__main__":
    sys.exit(main())
