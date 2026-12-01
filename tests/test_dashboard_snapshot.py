import json
import re
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest import mock

import weekly_holdings_pnl_sync as weekly
from dashboard import calc, snapshot, source
from dashboard.prices import TAIPEI_TZ, Quote, QuoteStatus
from holdings import update_holdings_pine as holdings_sync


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


def weekly_snapshot(content: str, prices) -> "weekly.MarketSnapshot":
    payload = {
        "holdings": holdings_sync.parse_existing_holdings(content),
        "usd_balances": [
            {"exchange": exchange, "usd_balance": balance}
            for exchange, balance in holdings_sync.parse_existing_usd(content).items()
        ],
    }

    def fetch_market_prices(symbols, us_symbols):
        quoted = {"0050": prices["0050"], "USD/TWD": prices["USD/TWD"]}
        labels = {}
        for symbol in symbols:
            labels[symbol] = weekly.CRYPTO_PRICE_SOURCE_MAP[symbol][0]
            quoted[labels[symbol]] = prices[symbol]
        for symbol in us_symbols:
            labels[symbol] = f"{symbol}/USD"
            quoted[labels[symbol]] = prices[symbol]
        return quoted, labels, []

    with mock.patch.object(weekly, "fetch_market_prices", fetch_market_prices):
        return weekly.calculate_market_snapshot(payload, content)


class PortfolioFromSourceTest(unittest.TestCase):
    def test_current_file_reads_converts_and_computes(self) -> None:
        result = snapshot.evaluate(source.parse_source(PNL_CONTENT), fresh_quotes(), NOW)

        self.assertIsNotNone(result)
        self.assertEqual(list(result.dashboard.assets), [asset.symbol for asset in calc.ASSETS])

    def test_same_numbers_as_the_weekly_sync(self) -> None:
        # (1 + 1e16) - 1e16 is 0 but (-1e16 + 1e16) + 1 is 1, so these catch a different summation order.
        content = PNL_CONTENT
        for name, literal in {
            "BANK1_AVAL": "1.0",
            "BANK2_AVAL": "10000000000000000.0",
            "BANK3_AVAL": "-10000000000000000.0",
            "BANK4_AVAL": "0.0",
            "BYBIT_EXCHANGE_USD": "1.0",
            "OKX_EXCHANGE_USD": "10000000000000000.0",
            "KRAKEN_EXCHANGE_USD": "-10000000000000000.0",
        }.items():
            content = set_constant(content, name, literal)

        d = calc.compute(snapshot.portfolio_from_source(source.parse_source(content)), PRICES)
        expected = weekly_snapshot(content, PRICES)

        self.assertEqual(d.cash, expected.cash_twd)
        self.assertEqual(d.total_assets, expected.total_assets_twd)
        self.assertEqual(d.cost, expected.all_cost_twd)
        self.assertEqual(d.pnl, expected.speculation_pnl_twd)
        self.assertEqual(d.pnl_ratio, expected.speculation_pnl_ratio)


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
            {"status": "fresh", "value": 60255.945, "fetched_at": "2026-12-01T10:49:05+08:00", "error": None},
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
