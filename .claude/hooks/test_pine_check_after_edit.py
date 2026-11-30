import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


HOOK = Path(__file__).resolve().parent / "pine_check_after_edit.py"
REPO_ROOT = HOOK.parents[2]


def run_hook(payload: object) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(HOOK)], input=json.dumps(payload), capture_output=True, text=True
    )


def edit_of(path: Path) -> dict:
    return {"tool_name": "Edit", "tool_input": {"file_path": str(path)}}


class PineCheckAfterEditTest(unittest.TestCase):
    def test_intact_file_passes(self) -> None:
        self.assertEqual(run_hook(edit_of(REPO_ROOT / "PNLRebalance")).returncode, 0)

    def test_other_files_are_ignored(self) -> None:
        self.assertEqual(run_hook(edit_of(REPO_ROOT / "AGENTS.md")).returncode, 0)

    def test_payload_without_a_file_path_is_ignored(self) -> None:
        self.assertEqual(run_hook({"tool_name": "Edit", "tool_input": {}}).returncode, 0)

    def test_same_name_outside_the_repo_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            stray = Path(directory) / "PNLRebalance"
            stray.write_text("not the real file", encoding="utf-8")
            self.assertEqual(run_hook(edit_of(stray)).returncode, 0)

    def test_broken_file_blocks_with_the_problem_list(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            copy_root = Path(directory)
            for name in ("check_pnl_rebalance.py", "update_pnl_history.py", "weekly_holdings_pnl_sync.py"):
                shutil.copy(REPO_ROOT / name, copy_root / name)
            shutil.copytree(REPO_ROOT / "holdings", copy_root / "holdings")
            content = (REPO_ROOT / "PNLRebalance").read_text(encoding="utf-8")
            broken = copy_root / "PNLRebalance"
            broken.write_text(content.replace("// === AUTO-GENERATED USD END ===", ""), encoding="utf-8")

            result = run_hook(edit_of(broken))

        self.assertEqual(result.returncode, 2)
        self.assertIn("AUTO-GENERATED USD END", result.stderr)


if __name__ == "__main__":
    unittest.main()
