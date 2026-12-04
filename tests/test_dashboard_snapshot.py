import json
import re
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

from dashboard import calc, snapshot, source
from dashboard.prices import TAIPEI_TZ, Quote, QuoteStatus
from tests.test_weekly_sync_migration import CRYPTO_ROWS, MSTR_ROW, pinned_template, with_blocks


REPO_ROOT = Path(__file__).resolve().parent.parent
PNL_CONTENT = (REPO_ROOT / "PNLRebalance").read_text(encoding="utf-8")
NOW = datetime(2026, 12, 1, 10, 49, 5, tzinfo=TAIPEI_TZ)
PRICES = {
    "0050": 150.25,
    "MSTR": 301.7,
    "BTC": 60255.945,
    "ETH": 1688.84,
    "ADA": 0.1513,
    "BNB": 561.0,
    "CRO": 0.039405,
    "USD/TWD": 32.846,
}


def fresh_quotes(prices=PRICES):
    return {key: Quote(QuoteStatus.FRESH, value, NOW, None) for key, value in prices.items()}


def set_constant(content: str, name: str, literal: str) -> str:
    updated, count = re.subn(
        rf"^(\s*var float {re.escape(name)} = )[-\d.]+", rf"\g<1>{literal}", content, flags=re.MULTILINE
    )
    assert count == 1, name
    return updated


# (1 + 1e16) - 1e16 is 0 but (-1e16 + 1e16) + 1 is 1, so these banks and exchanges only
# sum to the expected cash in the order the weekly sync used before the migration.
SUMMATION_PAYLOAD = {
    "holdings": CRYPTO_ROWS + [MSTR_ROW],
    "usd_balances": [
        {"exchange": "bybit", "usd_balance": 1.0},
        {"exchange": "okx", "usd_balance": 1e16},
        {"exchange": "kraken", "usd_balance": -1e16},
    ],
    "cash_liability": [
        {"key": "BANK1_AVAL", "value": 1.0},
        {"key": "BANK2_AVAL", "value": 1e16},
        {"key": "BANK3_AVAL", "value": -1e16},
        {"key": "BITO_AVAL", "value": 12.5},
        {"key": "VISA_AVAL", "value": 27000},
        {"key": "DEBT", "value": -866366},
    ],
}


class PortfolioFromSourceTest(unittest.TestCase):
    def test_current_file_reads_converts_and_computes(self) -> None:
        result = snapshot.evaluate(source.parse_source(PNL_CONTENT), fresh_quotes(), NOW)

        self.assertIsNotNone(result)
        self.assertEqual(list(result.dashboard.assets), [asset.symbol for asset in calc.ASSETS])

    def test_sold_out_0050_adds_its_realized_gain_to_the_pnl(self) -> None:
        def pnl(cost: str, income: str) -> float:
            content = PNL_CONTENT
            for name, expression in (
                ("_0050_POSITION_BOUGHT", "3400"),
                ("_0050_COST", cost),
                ("_0050_POSITION_SOLD", "3400"),
                ("_0050_INCOME", income),
            ):
                content, count = re.subn(
                    rf"^(\s*var float {name} = )[^/\n]*", rf"\g<1>{expression} ", content, flags=re.MULTILINE
                )
                self.assertEqual(count, 1, name)
            return calc.compute(snapshot.portfolio_from_source(source.parse_source(content)), PRICES).pnl

        self.assertAlmostEqual(pnl("241959", "344242") - pnl("0", "0"), 344242 - 241959)

    def test_same_numbers_as_the_pre_migration_weekly_sync(self) -> None:
        content = with_blocks(pinned_template(), SUMMATION_PAYLOAD)

        d = calc.compute(snapshot.portfolio_from_source(source.parse_source(content)), PRICES)

        # What calculate_market_snapshot, removed in T7, returned for this file and payload.
        self.assertEqual(d.cash, 410.57499999999993)
        self.assertEqual(d.total_assets, 2065123.3769507878)
        self.assertEqual(d.cost, 3341548.425)
        self.assertEqual(d.pnl, -389993.62304921204)
        self.assertEqual(d.pnl_ratio, -0.11671045079923152)


def quotes_with_changes(changes):
    return {key: Quote(QuoteStatus.FRESH, value, NOW, None, changes.get(key)) for key, value in PRICES.items()}


ALL_MOVE = {key: 0.0 for key in PRICES}


class TodayTest(unittest.TestCase):
    def setUp(self) -> None:
        self.source = source.parse_source(PNL_CONTENT)

    def today(self, changes):
        return snapshot.evaluate(self.source, quotes_with_changes(changes), NOW).today

    def test_flat_day_is_zero(self) -> None:
        today = self.today(ALL_MOVE)

        self.assertAlmostEqual(today.pnl_twd, 0)
        self.assertAlmostEqual(today.assets["BTC"].twd, 0)
        self.assertAlmostEqual(today.fx_twd, 0)

    def test_a_coin_move_is_its_value_change_and_nothing_else(self) -> None:
        now = snapshot.evaluate(self.source, quotes_with_changes(ALL_MOVE), NOW).dashboard
        today = self.today({**ALL_MOVE, "BTC": 0.25})

        btc = now.assets["BTC"].value_twd
        self.assertAlmostEqual(today.assets["BTC"].twd, btc - btc / 1.25, places=6)
        self.assertAlmostEqual(today.assets["BTC"].ratio, 0.25)
        self.assertAlmostEqual(today.pnl_twd, today.assets["BTC"].twd, places=6)
        self.assertAlmostEqual(today.assets["ETH"].twd, 0)

    def test_the_rate_moves_usd_assets_and_usd_cash(self) -> None:
        today = self.today({**ALL_MOVE, "USD/TWD": 0.01})

        self.assertAlmostEqual(today.assets["0050"].twd, 0)
        self.assertGreater(today.assets["BTC"].twd, 0)
        self.assertAlmostEqual(today.assets["BTC"].ratio, 0.01)
        self.assertAlmostEqual(today.pnl_twd, sum(item.twd for item in today.assets.values()) + today.fx_twd, places=6)

    def test_a_missing_reference_for_a_held_asset_leaves_no_today(self) -> None:
        self.assertIsNone(self.today({key: 0.0 for key in PRICES if key != "BTC"}))
        self.assertIsNone(self.today({key: 0.0 for key in PRICES if key != "USD/TWD"}))

    def test_a_missing_reference_for_an_asset_not_held_is_ignored(self) -> None:
        sold_out = [symbol for symbol, row in snapshot.evaluate(self.source, fresh_quotes(), NOW).dashboard.assets.items() if row.position == 0]
        self.assertTrue(sold_out, "the current file holds every asset; pick another case")
        today = self.today({key: 0.01 for key in PRICES if key not in sold_out})

        self.assertIsNotNone(today)
        self.assertAlmostEqual(today.assets[sold_out[0]].twd, 0)

    def test_today_in_the_snapshot(self) -> None:
        result = snapshot.evaluate(self.source, quotes_with_changes({**ALL_MOVE, "ETH": -0.1}), NOW)

        body = json.loads(json.dumps(snapshot.snapshot_json(result, True, quotes_with_changes({}), None, NOW)))

        self.assertAlmostEqual(body["today"]["assets"]["ETH"]["ratio"], -0.1)
        self.assertEqual(set(body["today"]), {"pnl_twd", "ratio", "assets", "cash", "fx_twd"})


class SnapshotJsonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.source = source.parse_source(PNL_CONTENT)
        self.result = snapshot.evaluate(self.source, fresh_quotes(), NOW)

    def test_fresh_snapshot(self) -> None:
        body = json.loads(json.dumps(snapshot.snapshot_json(self.result, True, fresh_quotes(), None, NOW)))
        last = self.source.history[-1]

        self.assertEqual(body["state"], "fresh")
        self.assertEqual(body["errors"], [])
        self.assertEqual(body["updated_at"], "2026-12-01T10:49:05+08:00")
        self.assertEqual(body["computed_at"], "2026-12-01T10:49:05+08:00")
        self.assertEqual(
            body["quotes"]["BTC"],
            {"status": "fresh", "value": 60255.945, "fetched_at": "2026-12-01T10:49:05+08:00", "error": None, "change": None},
        )
        self.assertEqual(body["last_record"], {"date": last.day.isoformat(), "pnl_twd": last.pnl_twd})
        self.assertEqual(len(body["history"]), len(self.source.history))
        self.assertEqual(body["pnl_change"], self.result.dashboard.pnl - last.pnl_twd)
        self.assertEqual(body["dashboard"]["total_assets"], self.result.dashboard.total_assets)
        self.assertEqual(list(body["dashboard"]["categories"]), list(calc.CATEGORIES))
        self.assertEqual(body["dashboard"]["assets"]["BTC"]["status"], self.result.dashboard.assets["BTC"].status.value)
        self.assertEqual(body["dashboard"]["todo_assets"], list(self.result.dashboard.todo_assets))

    def test_missing_quote_after_a_success_keeps_the_last_result(self) -> None:
        quotes = dict(fresh_quotes())
        quotes["MSTR"] = Quote(QuoteStatus.MISSING, None, None, "URLError: down")
        later = NOW + timedelta(minutes=1)

        self.assertIsNone(snapshot.evaluate(self.source, quotes, later))
        body = snapshot.snapshot_json(self.result, False, quotes, None, later)

        self.assertEqual(body["state"], "stale")
        self.assertEqual(body["computed_at"], "2026-12-01T10:49:05+08:00")
        self.assertEqual(body["updated_at"], "2026-12-01T10:50:05+08:00")
        self.assertEqual(body["dashboard"]["total_assets"], self.result.dashboard.total_assets)
        self.assertEqual(body["errors"], ["MSTR 沒有報價，顯示 10:49 的結果"])

    def test_never_computed_is_not_ready(self) -> None:
        quotes = dict(fresh_quotes())
        quotes["USD/TWD"] = Quote(QuoteStatus.MISSING, None, None, "URLError: down")

        body = snapshot.snapshot_json(None, False, quotes, None, NOW)

        self.assertEqual(body["state"], "not_ready")
        self.assertIsNone(body["dashboard"])
        self.assertIsNone(body["pnl_change"])
        self.assertEqual(body["errors"], ["報價尚未就緒：USD/TWD"])

    def test_file_error_is_reported_alongside_the_numbers(self) -> None:
        body = snapshot.snapshot_json(self.result, True, fresh_quotes(), "missing marker", NOW)

        self.assertEqual(body["state"], "fresh")
        self.assertEqual(body["errors"], ["PNLRebalance 讀取失敗：missing marker"])
        self.assertIsNotNone(body["dashboard"])

    def test_no_history_has_no_change(self) -> None:
        result = snapshot.Result(self.result.dashboard, [], NOW)

        body = snapshot.snapshot_json(result, True, fresh_quotes(), None, NOW)

        self.assertEqual((body["history"], body["last_record"], body["pnl_change"]), ([], None, None))
        self.assertEqual((body["history_high"], body["history_low"]), (None, None))

    def test_dates_are_iso(self) -> None:
        result = snapshot.Result(self.result.dashboard, [source.PnlRecord(date(2026, 11, 23), -639775.0)], NOW)

        body = snapshot.snapshot_json(result, True, fresh_quotes(), None, NOW)

        self.assertEqual(body["history"], [{"date": "2026-11-23", "pnl_twd": -639775.0}])
        self.assertEqual(body["pnl_change"], self.result.dashboard.pnl + 639775.0)


if __name__ == "__main__":
    unittest.main()
