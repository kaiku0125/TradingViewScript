import re
import unittest
from datetime import date
from pathlib import Path

from dashboard import source
from holdings import update_holdings_pine as holdings_sync


REPO_ROOT = Path(__file__).resolve().parent.parent
PNL_CONTENT = (REPO_ROOT / "PNLRebalance").read_text(encoding="utf-8")

CRYPTO_BLOCK = """// === AUTO-GENERATED START ===
var string[] symbols = array.from("BTC", "ETH", "ADA", "BNB", "CRO")
var float[] buyQtys = array.from(1.5, 2.0, 3.0, 4.0, 5.0)
var float[] buyCosts = array.from(1000.0, 200.0, 30.0, 40.0, 50.0)
var float[] sellQtys = array.from(0.5, 0.0, 1.0, 0.0, 0.0)
var float[] sellIncomes = array.from(600.0, 0.0, 20.0, 0.0, 0.0)
// === AUTO-GENERATED END ==="""
EMPTY_US_BLOCK = """// === AUTO-GENERATED US STOCK START ===
var string[] usSymbols = array.new_string()
var float[] usBuyQtys = array.new_float()
var float[] usBuyCosts = array.new_float()
var float[] usSellQtys = array.new_float()
var float[] usSellIncomes = array.new_float()
// === AUTO-GENERATED US STOCK END ==="""
CASH_LIABILITY_BLOCK = """// === AUTO-GENERATED CASH LIABILITY START ===
var float BANK1_AVAL = 100.0
var float BANK2_AVAL = 200.0
var float BANK3_AVAL = 300.0
var float BANK4_AVAL = 400.0
var float BITO_AVAL = 5.0
var float VISA_AVAL = 6.0
var float DEBT = -700.0
// === AUTO-GENERATED CASH LIABILITY END ==="""


def set_constant(content: str, name: str, expression: str) -> str:
    updated, count = re.subn(
        rf"^(\s*var float {re.escape(name)} = )[^/\n]*", rf"\g<1>{expression} ", content, flags=re.MULTILINE
    )
    assert count == 1, name
    return updated


def fixture_content() -> str:
    content = holdings_sync.replace_named_block(
        PNL_CONTENT, holdings_sync.HOLDINGS_BLOCK_START, holdings_sync.HOLDINGS_BLOCK_END, CRYPTO_BLOCK
    )
    content = holdings_sync.replace_named_block(
        content, holdings_sync.US_STOCK_BLOCK_START, holdings_sync.US_STOCK_BLOCK_END, EMPTY_US_BLOCK
    )
    content = holdings_sync.replace_named_block(
        content,
        holdings_sync.CASH_LIABILITY_BLOCK_START,
        holdings_sync.CASH_LIABILITY_BLOCK_END,
        CASH_LIABILITY_BLOCK,
    )
    content = set_constant(content, "PIONEX_BTC_POSITION", "0.25")
    content = set_constant(content, "PIONEX_BTC_COST", "80")
    content = set_constant(content, "OKX_EXCHANGE_USD", "12.5")
    content = set_constant(content, "_0050_POSITION_BOUGHT", "400 + 600")
    content = set_constant(content, "_0050_COST", "27780 + 30000")
    content = set_constant(content, "_0050_POSITION_SOLD", "200")
    content = set_constant(content, "_0050_INCOME", "9000")
    return content


class CurrentFileTest(unittest.TestCase):
    def test_current_file_reads(self) -> None:
        data = source.load_source(REPO_ROOT / "PNLRebalance")

        self.assertEqual(list(data.assets), ["0050", "MSTR", "BTC", "ETH", "ADA", "BNB", "CRO"])
        self.assertEqual(
            data.category_ratios, {"cash": 20.0, "speculation": 80.0, "crypto": 90.0, "tw": 5.0, "us": 5.0}
        )
        self.assertEqual(
            data.asset_ratios,
            {"0050": 100.0, "MSTR": 100.0, "BTC": 50.0, "ETH": 20.0, "ADA": 10.0, "BNB": 10.0, "CRO": 10.0},
        )
        self.assertEqual(data.history[0], source.PnlRecord(date(2022, 5, 28), 5161.0))
        self.assertEqual(len(data.history), PNL_CONTENT.count("array.push(rdArray, newData("))


class FormulaTest(unittest.TestCase):
    def setUp(self) -> None:
        self.data = source.parse_source(fixture_content())

    def test_crypto_totals_follow_the_file_formulas(self) -> None:
        self.assertEqual(self.data.assets["BTC"], source.AssetTotals(1.75, 1080.0, 0.5, 600.0))
        self.assertEqual(self.data.assets["ADA"], source.AssetTotals(3.0, 30.0, 1.0, 20.0))
        self.assertEqual(self.data.assets["CRO"], source.AssetTotals(5.0, 50.0, 0.0, 0.0))

    def test_0050_totals_come_from_its_constants(self) -> None:
        self.assertEqual(self.data.assets["0050"], source.AssetTotals(1000.0, 57780.0, 200.0, 9000.0))

    def test_stock_cost_is_what_went_in_minus_what_came_out(self) -> None:
        self.assertEqual(self.data.all_stocks_cost_twd, 57780.0 - 9000.0)

    def test_empty_us_block_is_a_zero_mstr_position(self) -> None:
        self.assertEqual(self.data.assets["MSTR"], source.AssetTotals(0.0, 0.0, 0.0, 0.0))

    def test_cash_and_liability(self) -> None:
        self.assertEqual(
            self.data.bank_twd, {"BANK1_AVAL": 100.0, "BANK2_AVAL": 200.0, "BANK3_AVAL": 300.0, "BANK4_AVAL": 400.0}
        )
        self.assertEqual(self.data.bito_usd, 5.0)
        self.assertEqual(self.data.visa_usd, 6.0)
        self.assertEqual(self.data.debt_twd, -700.0)
        self.assertEqual(self.data.exchange_usd["okx"], 12.5)
        self.assertEqual(sum(self.data.exchange_usd.values()), 12.5)


class BrokenFileTest(unittest.TestCase):
    def assert_problem(self, content: str, fragment: str) -> None:
        with self.assertRaises(source.SourceError) as caught:
            source.parse_source(content)
        self.assertTrue(
            any(fragment in problem for problem in caught.exception.problems), caught.exception.problems
        )

    def test_missing_marker(self) -> None:
        broken = PNL_CONTENT.replace(holdings_sync.US_STOCK_BLOCK_START, "")
        self.assert_problem(broken, holdings_sync.US_STOCK_BLOCK_START)

    def test_missing_ratio_constant(self) -> None:
        broken, count = re.subn(r"^var float BNB_CRYPTO_RATIO = .*\n", "", PNL_CONTENT, flags=re.MULTILINE)
        self.assertEqual(count, 1)
        self.assert_problem(broken, "BNB_CRYPTO_RATIO")

    def test_reordered_crypto_symbols(self) -> None:
        broken = PNL_CONTENT.replace('"BTC", "ETH"', '"ETH", "BTC"', 1)
        self.assertNotEqual(broken, PNL_CONTENT)
        self.assert_problem(broken, "crypto symbols")

    def test_missing_history_block(self) -> None:
        broken = PNL_CONTENT.replace("if array.size(rdArray) == 0", "if array.size(rdArray) < 1")
        self.assert_problem(broken, "rdArray")


if __name__ == "__main__":
    unittest.main()
