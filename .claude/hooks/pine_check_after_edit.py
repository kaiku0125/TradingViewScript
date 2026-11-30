#!/usr/bin/env python3
"""PostToolUse hook: after an edit to PNLRebalance, run check_pnl_rebalance.py.

The check that sits beside the edited file is the one that runs, so an edit
inside a worktree is checked with that worktree's scripts. Exit code 2 sends
the problems back to the agent.
"""

import json
import subprocess
import sys
from pathlib import Path
from typing import Optional


TARGET_NAME = "PNLRebalance"
CHECK_SCRIPT = "check_pnl_rebalance.py"


def edited_target(payload: dict) -> Optional[Path]:
    file_path = (payload.get("tool_input") or {}).get("file_path")
    if not file_path:
        return None
    path = Path(file_path)
    if path.name != TARGET_NAME:
        return None
    if not (path.parent / CHECK_SCRIPT).is_file():
        return None
    return path


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0

    target = edited_target(payload)
    if target is None:
        return 0

    result = subprocess.run(
        [sys.executable, CHECK_SCRIPT, str(target)],
        cwd=target.parent,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return 0

    print(result.stderr.strip() or result.stdout.strip(), file=sys.stderr)
    print("Fix these before continuing; the weekly sync reads this file.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
