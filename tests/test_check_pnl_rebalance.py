import re
import unittest
from pathlib import Path

import check_pnl_rebalance as check
import weekly_holdings_pnl_sync as weekly
from holdings import update_holdings_pine as holdings_sync


REPO_ROOT = Path(__file__).resolve().parent.parent
PNL_CONTENT = (REPO_ROOT / "PNLRebalance").read_text(encoding="utf-8")


class CheckPnlRebalanceTest(unittest.TestCase):
    def test_current_file_passes(self) -> None:
        self.assertEqual(check.check_content(PNL_CONTENT), [])

    def test_missing_marker_is_reported(self) -> None:
        broken = PNL_CONTENT.replace(holdings_sync.USD_BLOCK_END, "")
        self.assertTrue(any(holdings_sync.USD_BLOCK_END in problem for problem in check.check_content(broken)))

    def test_duplicated_marker_is_reported(self) -> None:
        marker = holdings_sync.HOLDINGS_BLOCK_START
        broken = PNL_CONTENT.replace(marker, f"{marker}\n{marker}")
        self.assertTrue(any("appears 2 times" in problem for problem in check.check_content(broken)))

    def test_reordered_crypto_symbols_are_reported(self) -> None:
        broken = PNL_CONTENT.replace('"BTC", "ETH"', '"ETH", "BTC"', 1)
        self.assertNotEqual(broken, PNL_CONTENT)
        self.assertTrue(any("crypto symbols" in problem for problem in check.check_content(broken)))

    def test_ternary_in_a_weekly_constant_is_reported(self) -> None:
        broken, count = re.subn(
            r"^(\s*var float ALL_STOCKS_COST = ).*$", r"\1true ? 1 : 2", PNL_CONTENT, flags=re.MULTILINE
        )
        self.assertEqual(count, 1)
        self.assertTrue(any("ALL_STOCKS_COST" in problem for problem in check.check_content(broken)))

    def test_missing_history_block_is_reported(self) -> None:
        broken = PNL_CONTENT.replace("if array.size(rdArray) == 0", "if array.size(rdArray) < 1")
        self.assertTrue(any("rdArray" in problem for problem in check.check_content(broken)))

    def test_ratio_constant_the_sync_now_reads_is_reported(self) -> None:
        broken, count = re.subn(
            r"^(\s*var float CASH_RATIO = ).*$", r"\1true ? 20 : 30", PNL_CONTENT, flags=re.MULTILINE
        )
        self.assertEqual(count, 1)
        self.assertTrue(any("CASH_RATIO" in problem for problem in check.check_content(broken)))

    def test_constant_list_matches_what_the_weekly_sync_reads(self) -> None:
        self.assertEqual(sorted(weekly.SYNC_FILE_CONSTANTS), sorted(check.WEEKLY_SYNC_CONSTANTS))
        weekly_source = (REPO_ROOT / "weekly_holdings_pnl_sync.py").read_text(encoding="utf-8")
        read_directly = re.findall(r"parse_numeric_constant\(pnl_content, [\"'](\w+)[\"']\)", weekly_source)
        self.assertLessEqual(set(read_directly), set(check.WEEKLY_SYNC_CONSTANTS))


if __name__ == "__main__":
    unittest.main()
