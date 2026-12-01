"""The weekly sync on dashboard.calc and dashboard.prices gives the pre-migration results.

The expected snapshots, record and summary files are what calculate_market_snapshot and
fetch_market_prices, the pre-migration code removed in T7, produced on these fixed inputs.
Every quote is served by a fake fetch, so nothing here touches the network, git,
Telegram or Notion.
"""

import contextlib
import copy
import dataclasses
import functools
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

import pine_constants
import update_pnl_history as pnl_history
import weekly_holdings_pnl_sync as weekly
from dashboard import prices as price_feed
from holdings import update_holdings_pine as holdings_sync


REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (REPO_ROOT / "PNLRebalance").read_text(encoding="utf-8")
SUMMARY_DIR = REPO_ROOT / "tests" / "fixtures" / "weekly_sync_summary"
RECORD_DATE = (2030, 1, 7)
PRICES = {
    "BTC": 60255.945,
    "ETH": 1688.84,
    "ADA": 0.1513,
    "BNB": 561.0,
    "CRO": 0.039405,
    "MSTR": 301.7,
    "0050": 150.25,
    "USD/TWD": 32.846,
}
CRYPTO_ROWS = [
    {"symbol": "BTC", "buy_qty": 0.7487, "buy_cost": 40849, "sell_qty": 0.3263, "sell_income": 9755},
    {"symbol": "ETH", "buy_qty": 12.55, "buy_cost": 21486, "sell_qty": 5.55, "sell_income": 17084},
    {"symbol": "ADA", "buy_qty": 39575, "buy_cost": 11883, "sell_qty": 5299, "sell_income": 6428},
    {"symbol": "BNB", "buy_qty": 16.54, "buy_cost": 7872, "sell_qty": 6.667, "sell_income": 6878},
    {"symbol": "CRO", "buy_qty": 122800, "buy_cost": 14439, "sell_qty": 20178, "sell_income": 5959.89},
]
MSTR_ROW = {"symbol": "MSTR", "buy_qty": 2.5, "buy_cost": 300, "sell_qty": 0, "sell_income": 0}
SOL_ROW = {"symbol": "SOL", "buy_qty": 10, "buy_cost": 1500, "sell_qty": 2, "sell_income": 400}
PAYLOAD = {
    "updated_at": "2030-01-06T01:00:00.000Z",
    "holdings": CRYPTO_ROWS + [MSTR_ROW],
    "usd_balances": [
        {"exchange": "okx", "usd_balance": 3772.5},
        {"exchange": "binance", "usd_balance": 120.25},
    ],
    "cash_liability": [
        {"key": "BANK1_AVAL", "value": 114639},
        {"key": "BANK3_AVAL", "value": 112801},
        {"key": "BANK4_AVAL", "value": 5448},
        {"key": "BITO_AVAL", "value": 12.5},
        {"key": "VISA_AVAL", "value": 27000},
        {"key": "DEBT_CARD", "value": -66366},
        {"key": "DEBT_LOAN", "value": -800000},
    ],
}
PAYLOADS = {
    "coins and MSTR": PAYLOAD,
    "no MSTR row": dict(PAYLOAD, holdings=CRYPTO_ROWS),
    "unsupported coin": dict(PAYLOAD, holdings=CRYPTO_ROWS[:2] + [SOL_ROW] + CRYPTO_ROWS[2:] + [MSTR_ROW]),
}
# The file constants the sync reads outside the generated blocks, pinned so the tests
# do not move with the weekly data commits.
PINNED_CONSTANTS = {
    "_0050_POSITION_BOUGHT": "400 + 3000",
    "_0050_COST": "27780 + 214179",
    "_0050_POSITION_SOLD": "1200",
    "_0050_INCOME": "120000",
    "ALL_STOCKS_COST": "_0050_COST",
    "ALL_CRYPTO_COST": "3100000",
}


def pinned_template() -> str:
    content = TEMPLATE
    for name, expression in PINNED_CONSTANTS.items():
        content, count = re.subn(
            rf"^(\s*var float {re.escape(name)} = ).*$", rf"\g<1>{expression}", content, flags=re.MULTILINE
        )
        assert count == 1, name
    return content


def with_blocks(content: str, payload: dict) -> str:
    """The file after the sync writes the payload's generated blocks, which it does before pricing."""
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "PNLRebalance"
        path.write_text(content, encoding="utf-8")
        holdings_sync.update_pnl_file(
            path,
            holdings_sync.build_holdings_blocks(payload),
            holdings_sync.build_usd_pine(payload),
            holdings_sync.build_cash_liability_pine(payload),
        )
        return path.read_text(encoding="utf-8")


LABELED_PRICES = {
    "BTC/USD": PRICES["BTC"],
    "ETH/USD": PRICES["ETH"],
    "ADA/USDT": PRICES["ADA"],
    "BNB/USDT": PRICES["BNB"],
    "CRO/USD": PRICES["CRO"],
    "MSTR/USD": PRICES["MSTR"],
    "0050": PRICES["0050"],
    "USD/TWD": PRICES["USD/TWD"],
}
COIN_POSITIONS = {
    "0050": 2200.0,
    "BTC": 0.42240000000000005,
    "ETH": 7.000000000000001,
    "ADA": 34276.0,
    "BNB": 9.873,
    "CRO": 102622.0,
}
COIN_COSTS = {"BTC": 23047, "ETH": 11985, "ADA": 10292, "BNB": 4699, "CRO": 12067}
COIN_PNL_TWD = {
    "BTC": 78998.28142412809,
    "ETH": -5357.839519999966,
    "ADA": -167713.0292552,
    "BNB": 27582.527037999986,
    "CRO": -263529.37323613995,
}
WITH_MSTR = weekly.MarketSnapshot(
    prices=LABELED_PRICES,
    positions={**COIN_POSITIONS, "MSTR": 2.5},
    costs={**COIN_COSTS, "MSTR": 300},
    unrealized_pnl_twd={**COIN_PNL_TWD, "MSTR": 14920.295499999998},
    unsupported_symbols=[],
    exchange_usd=3892.75,
    cash_twd=361159.8415,
    total_assets_twd=2425872.6434507878,
    total_crypto_assets_twd=1709388.7064507878,
    total_us_stocks_assets_twd=24774.095499999996,
    all_cost_twd=3213687.1585,
    speculation_pnl_twd=-262132.35654921213,
    speculation_pnl_ratio=-0.08156747798424889,
)
# What calculate_market_snapshot returned for each payload, before T7 removed it.
EXPECTED_SNAPSHOTS = {
    "coins and MSTR": WITH_MSTR,
    "no MSTR row": weekly.MarketSnapshot(
        prices={label: value for label, value in LABELED_PRICES.items() if label != "MSTR/USD"},
        positions=COIN_POSITIONS,
        costs=COIN_COSTS,
        unrealized_pnl_twd=COIN_PNL_TWD,
        unsupported_symbols=[],
        exchange_usd=3892.75,
        cash_twd=361159.8415,
        total_assets_twd=2401098.547950788,
        total_crypto_assets_twd=1709388.7064507878,
        total_us_stocks_assets_twd=0.0,
        all_cost_twd=3213687.1585,
        speculation_pnl_twd=-286906.4520492122,
        speculation_pnl_ratio=-0.089276409898942,
    ),
    "unsupported coin": dataclasses.replace(
        WITH_MSTR,
        positions={
            "0050": 2200.0,
            "BTC": 0.42240000000000005,
            "ETH": 7.000000000000001,
            "SOL": 8.0,
            "ADA": 34276.0,
            "BNB": 9.873,
            "CRO": 102622.0,
            "MSTR": 2.5,
        },
        costs={"BTC": 23047, "ETH": 11985, "SOL": 1200, "ADA": 10292, "BNB": 4699, "CRO": 12067, "MSTR": 300},
        unsupported_symbols=["SOL"],
    ),
}
# The summary text calculate_market_snapshot's results printed, one file per payload.
SUMMARY_FILES = {
    "coins and MSTR": "coins_and_mstr.txt",
    "no MSTR row": "no_mstr_row.txt",
    "unsupported coin": "unsupported_coin.txt",
}
# The pnl history line the pre-migration flow wrote for PAYLOAD on RECORD_DATE.
EXPECTED_RECORD = (*RECORD_DATE, "-262132", " //-8.16%")
EXPECTED_NOTION_SYSTEM_PART = [
    "週別：2030-W01",
    "",
    "1. 本週總資產變化（系統填入）",
    "- 本週總資產變化：首次執行，尚無上次同步基準",
    "- 目前總資產：2,425,872.64 TWD",
    "- 目前 PNL：-262,132.36 TWD",
    "- 目前報酬率：-8.16%",
    "",
    "2. 本週最大獲利來源（系統填入）",
    "- 最大獲利來源：BTC（未實現損益 +78,998 TWD）",
    "- 交易所 USDT（計入現金）：3892.75 USD",
    "- 現金部位：361,160 TWD",
    "- 美股部位：24,774 TWD",
    "",
]


class RecordDayDatetime(datetime):
    """datetime with now() fixed on RECORD_DATE, for the summary's date and week lines."""

    @classmethod
    def now(cls, tz=None):
        return datetime(*RECORD_DATE, 9, 0, tzinfo=tz)


def expected_summary(name: str) -> list:
    return (SUMMARY_DIR / SUMMARY_FILES[name]).read_text(encoding="utf-8").splitlines()


def yahoo_chart(price: float) -> dict:
    return {"chart": {"result": [{"meta": {"regularMarketPrice": price}}]}}


def new_fetch_json(failing=(), usd_twd_from_yahoo=True):
    responses = {
        price_feed.COINBASE_URL.format(symbol="BTC"): {"data": {"amount": str(PRICES["BTC"])}},
        price_feed.COINBASE_URL.format(symbol="ETH"): {"data": {"amount": str(PRICES["ETH"])}},
        price_feed.COINBASE_URL.format(symbol="CRO"): {"data": {"amount": str(PRICES["CRO"])}},
        price_feed.BINANCE_URL.format(symbol="ADA"): {"price": str(PRICES["ADA"])},
        price_feed.BINANCE_URL.format(symbol="BNB"): {"price": str(PRICES["BNB"])},
        price_feed.YAHOO_CHART_URL.format(symbol="MSTR"): yahoo_chart(PRICES["MSTR"]),
        price_feed.TWSE_0050_URL: {"msgArray": [{"z": str(PRICES["0050"])}]},
        price_feed.YAHOO_CHART_URL.format(symbol="TWD=X"): yahoo_chart(PRICES["USD/TWD"]),
        price_feed.ER_API_USD_URL: {"rates": {"TWD": PRICES["USD/TWD"]}},
    }
    if not usd_twd_from_yahoo:
        failing = tuple(failing) + (price_feed.YAHOO_CHART_URL.format(symbol="TWD=X"),)

    def fetch(url: str):
        if url in failing:
            raise OSError(f"HTTP Error 503 for {url}")
        return copy.deepcopy(responses[url])

    return fetch


def new_snapshot(payload: dict, content: str) -> weekly.MarketSnapshot:
    return weekly.sync_market_snapshot(payload, content, weekly.fetch_sync_prices(fetch=new_fetch_json()))


def summary_lines(snapshot: weekly.MarketSnapshot) -> list:
    return weekly.build_summary_lines(
        holdings_updated=True,
        generated_updated=True,
        pnl_updated=True,
        trade_history_updated=False,
        commit_created=False,
        commit_reasons=[],
        holdings_summary=["BTC unchanged"],
        usd_summary=["okx unchanged"],
        cash_liability_summary=["BANK1_AVAL unchanged"],
        pnl_history_summary="appended",
        trade_history_summary="not run",
        notion_summary="not run",
        snapshot=snapshot,
        state_result="changed",
        source_updated_at="2030-01-06T01:00:00.000Z",
        state_checked_at="2030-01-07T09:00:00+08:00",
        previous_state=weekly.SyncState(None, None, None, None, None, None, 1_000_000.0, None),
    )


def history_entries(content: str) -> list:
    lines = content.splitlines()
    start, end = pnl_history.find_history_block(lines)
    return [(e.year, e.month, e.day, e.value_text, e.comment) for e in pnl_history.parse_history_entries(lines, start, end)]


class SameResultsAsBeforeMigrationTest(unittest.TestCase):
    def test_snapshot_pnl_ratio_and_summary_text_match(self) -> None:
        for name, payload in PAYLOADS.items():
            with self.subTest(case=name):
                content = with_blocks(pinned_template(), payload)
                expected = EXPECTED_SNAPSHOTS[name]
                new = new_snapshot(payload, content)

                self.assertEqual(new.speculation_pnl_twd, expected.speculation_pnl_twd)
                self.assertEqual(new.speculation_pnl_ratio, expected.speculation_pnl_ratio)
                self.assertEqual(new.unrealized_pnl_twd, expected.unrealized_pnl_twd)
                self.assertEqual(new, expected)
                with tempfile.TemporaryDirectory() as directory:
                    pnl_file = Path(directory) / "PNLRebalance"
                    pnl_file.write_text(content, encoding="utf-8")
                    with mock.patch.object(weekly, "DEFAULT_PNL_FILE", pnl_file), mock.patch.object(
                        weekly, "datetime", RecordDayDatetime
                    ):
                        self.assertEqual(summary_lines(new), expected_summary(name))

    def test_unsupported_coin_is_listed_and_left_out_of_the_totals(self) -> None:
        payload = PAYLOADS["unsupported coin"]
        content = with_blocks(pinned_template(), payload)
        with_sol = new_snapshot(payload, content)
        without_sol = new_snapshot(PAYLOAD, with_blocks(pinned_template(), PAYLOAD))

        self.assertEqual(with_sol.unsupported_symbols, ["SOL"])
        self.assertEqual(with_sol.positions["SOL"], 8)
        self.assertNotIn("SOL", with_sol.unrealized_pnl_twd)
        self.assertEqual(with_sol.speculation_pnl_twd, without_sol.speculation_pnl_twd)

    def test_summary_keeps_the_price_labels(self) -> None:
        content = with_blocks(pinned_template(), PAYLOAD)
        self.assertEqual(
            list(new_snapshot(PAYLOAD, content).prices),
            ["BTC/USD", "ETH/USD", "ADA/USDT", "BNB/USDT", "CRO/USD", "MSTR/USD", "0050", "USD/TWD"],
        )


class SyncQuotesTest(unittest.TestCase):
    def test_usd_twd_falls_back_to_er_api(self) -> None:
        fallback_rate = 31.5
        fetch = new_fetch_json(usd_twd_from_yahoo=False)

        def with_er_api_rate(url: str):
            if url == price_feed.ER_API_USD_URL:
                return {"rates": {"TWD": fallback_rate}}
            return fetch(url)

        self.assertEqual(weekly.fetch_sync_prices(fetch=with_er_api_rate)["USD/TWD"], fallback_rate)

    def test_any_failed_quote_raises_and_names_it(self) -> None:
        failing = (price_feed.YAHOO_CHART_URL.format(symbol="MSTR"),)
        with self.assertRaisesRegex(ValueError, "MSTR"):
            weekly.fetch_sync_prices(fetch=new_fetch_json(failing=failing))


class SyncMainTest(unittest.TestCase):
    """main() against a temp PNLRebalance, with the sheet, quotes and every side channel faked."""

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.pnl_file = root / "PNLRebalance"
        self.pnl_file.write_text(pinned_template(), encoding="utf-8")
        self.state_file = root / "state.json"
        self.output_file = root / "generated" / "holdings.pine"
        self.side_effects = {}

    def run_main(self, fetch) -> None:
        blocked = mock.Mock(side_effect=AssertionError("no network or subprocess in tests"))
        patches = [
            mock.patch.object(
                sys,
                "argv",
                [
                    "weekly_holdings_pnl_sync.py",
                    "--token", "test-token",
                    "--pnl-file", str(self.pnl_file),
                    "--state-file", str(self.state_file),
                    "--output", str(self.output_file),
                ],
            ),
            mock.patch.object(weekly, "load_local_env"),
            mock.patch.object(weekly, "ensure_expected_branch"),
            mock.patch.object(holdings_sync, "fetch_holdings", return_value=copy.deepcopy(PAYLOAD)),
            mock.patch.object(pnl_history, "get_default_date", return_value=RECORD_DATE),
            mock.patch.object(weekly, "fetch_sync_prices", functools.partial(weekly.fetch_sync_prices, fetch=fetch)),
            mock.patch.object(weekly, "datetime", RecordDayDatetime),
            mock.patch.object(weekly, "DEFAULT_PNL_FILE", self.pnl_file),
            mock.patch.object(weekly, "DEFAULT_WEEKLY_REVIEW_SUMMARY_FILE", self.pnl_file.parent / "review.md"),
            mock.patch.object(weekly, "urlopen", blocked),
            mock.patch.object(price_feed, "urlopen", blocked),
            mock.patch.object(holdings_sync, "urlopen", blocked),
            mock.patch.object(weekly.subprocess, "run", blocked),
        ]
        for name, result in (
            ("refresh_trade_history_snapshot", (False, "not run in tests")),
            ("sync_notion_weekly_review_best_effort", "not run in tests"),
            ("notify_telegram_best_effort", None),
            ("maybe_commit", False),
        ):
            side_effect = mock.Mock(return_value=result)
            self.side_effects[name] = side_effect
            patches.append(mock.patch.object(weekly, name, side_effect))
        with contextlib.ExitStack() as stack:
            for patch in patches:
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            weekly.main()

    def test_record_and_messages_match_the_pre_migration_flow(self) -> None:
        expected_file, _ = pnl_history.update_history_content(
            with_blocks(pinned_template(), PAYLOAD), -262132, *RECORD_DATE, "-8.16%"
        )

        self.run_main(new_fetch_json())

        written = self.pnl_file.read_text(encoding="utf-8")
        self.assertEqual(written, expected_file)
        self.assertIn(EXPECTED_RECORD, history_entries(written))

        telegram = self.side_effects["notify_telegram_best_effort"].call_args.args[0].splitlines()
        reference = expected_summary("coins and MSTR")
        snapshot_part = slice(reference.index("Price snapshot:"), reference.index("Holdings summary:"))
        self.assertEqual(
            telegram[telegram.index("Price snapshot:") : telegram.index("Holdings summary:")],
            reference[snapshot_part],
        )

        title, notion_lines = self.side_effects["sync_notion_weekly_review_best_effort"].call_args.args
        self.assertEqual(title, "Weekly Review 2030-W01")
        self.assertEqual(notion_lines[: len(EXPECTED_NOTION_SYSTEM_PART)], EXPECTED_NOTION_SYSTEM_PART)

        state = json.loads(self.state_file.read_text(encoding="utf-8"))
        self.assertEqual(state["last_speculation_pnl_twd"], WITH_MSTR.speculation_pnl_twd)
        self.assertEqual(state["last_total_assets_twd"], WITH_MSTR.total_assets_twd)

    def test_failed_quote_stops_the_sync_before_any_record(self) -> None:
        before = history_entries(self.pnl_file.read_text(encoding="utf-8"))
        failing = (price_feed.BINANCE_URL.format(symbol="BNB"),)

        with self.assertRaisesRegex(ValueError, "BNB"):
            self.run_main(new_fetch_json(failing=failing))

        self.assertEqual(history_entries(self.pnl_file.read_text(encoding="utf-8")), before)
        self.assertFalse(self.state_file.exists())
        for name in (
            "refresh_trade_history_snapshot",
            "maybe_commit",
            "sync_notion_weekly_review_best_effort",
            "notify_telegram_best_effort",
        ):
            self.side_effects[name].assert_not_called()
        # The holdings blocks are written before pricing, as before the migration.
        self.assertTrue(self.output_file.exists())


class ImportsTest(unittest.TestCase):
    def test_old_constant_names_still_work_through_the_sync_script(self) -> None:
        content = "var float A = 2\nvar float B = A * 3 + 1  // note"
        self.assertEqual(weekly.parse_numeric_constant(content, "B"), 7.0)
        self.assertEqual(weekly.extract_float_expressions(content), {"A": "2", "B": "A * 3 + 1"})
        self.assertEqual(weekly.safe_eval("A / 4", {"A": 2.0}), 0.5)
        self.assertEqual(pine_constants.parse_numeric_constant(content, "B"), 7.0)

    def test_check_and_dashboard_source_do_not_load_the_sync_script(self) -> None:
        code = (
            "import sys, check_pnl_rebalance, dashboard.source, dashboard.snapshot; "
            "sys.exit('weekly_holdings_pnl_sync' in sys.modules)"
        )
        result = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
