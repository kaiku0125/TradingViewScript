import unittest
from unittest import mock

import weekly_holdings_pnl_sync as weekly
from dashboard import calc
from dashboard.calc import Portfolio, Status, Targets, Trade

TARGETS = Targets(
    cash=20,
    speculation=80,
    tw=5,
    us=5,
    crypto=90,
    within={"0050": 100, "MSTR": 100, "BTC": 50, "ETH": 20, "ADA": 10, "BNB": 10, "CRO": 10},
)

# Expected values below are worked by hand from the PNLRebalance formulas.
# Sell ratios are 0, 1/4, 1/2 or 1 so the held-cost ceilings are exact.
GENERAL_TRADES = {
    "0050": Trade(bought=1000, buy_cost=80001, sold=250, sell_income=30000),
    "MSTR": Trade(bought=10, buy_cost=1500, sold=0, sell_income=0),
    "BTC": Trade(bought=2, buy_cost=60000.5, sold=1, sell_income=40000),
    "ETH": Trade(bought=8, buy_cost=16000, sold=2, sell_income=5000),
    "ADA": Trade(bought=40000, buy_cost=10000, sold=0, sell_income=0),
    "BNB": Trade(bought=4, buy_cost=2400, sold=2, sell_income=900),
    "CRO": Trade(bought=100000, buy_cost=20000, sold=50000, sell_income=4000),
}
GENERAL_BANKS = (60000.0, 40000.0, 0.0, 0.0)
GENERAL = Portfolio(
    trades=GENERAL_TRADES,
    bank_twd=sum(GENERAL_BANKS),
    bito_usd=1000,
    exchange_usd=500,
    visa_usd=100,
    debt_twd=-200000,
    stocks_cost_twd=80001,
    crypto_cost_twd=1000000,
    targets=TARGETS,
)
GENERAL_PRICES = {
    "USD/TWD": 30.0,
    "0050": 100.0,
    "MSTR": 200.0,
    "BTC": 50000.0,
    "ETH": 2000.0,
    "ADA": 0.5,
    "BNB": 500.0,
    "CRO": 0.125,
}
GENERAL_TOTAL = 2957500

SOLD_OUT_TRADES = {
    "0050": Trade(bought=3400, buy_cost=241959, sold=3400, sell_income=344242),
    "BTC": Trade(bought=1, buy_cost=24000, sold=0, sell_income=0),
    "ETH": Trade(0, 0, 0, 0),
    "ADA": Trade(0, 0, 0, 0),
    "BNB": Trade(0, 0, 0, 0),
    "CRO": Trade(0, 0, 0, 0),
}
SOLD_OUT_BANKS = (200000.0, 0.0, 0.0, 0.0)
SOLD_OUT = Portfolio(
    trades=SOLD_OUT_TRADES,
    bank_twd=sum(SOLD_OUT_BANKS),
    bito_usd=0,
    exchange_usd=0,
    visa_usd=0,
    debt_twd=0,
    stocks_cost_twd=241959,
    crypto_cost_twd=768000,
    targets=TARGETS,
)
SOLD_OUT_PRICES = {
    "USD/TWD": 32.0,
    "0050": 96.9,
    "MSTR": 79.55,
    "BTC": 25000.0,
    "ETH": 1600.0,
    "ADA": 0.5,
    "BNB": 500.0,
    "CRO": 0.125,
}


class GeneralCaseTest(unittest.TestCase):
    def setUp(self) -> None:
        self.d = calc.compute(GENERAL, GENERAL_PRICES)

    def test_totals(self) -> None:
        d = self.d
        self.assertAlmostEqual(d.cash_bank_twd, 100000)
        self.assertAlmostEqual(d.cash_usd_twd, 45000)
        self.assertAlmostEqual(d.cash, 145000)
        self.assertAlmostEqual(d.investments, 2812500)
        self.assertAlmostEqual(d.total_assets, GENERAL_TOTAL)
        self.assertAlmostEqual(d.debt, -200000)
        self.assertAlmostEqual(d.net_worth, 2757500)
        self.assertAlmostEqual(d.debt_ratio, 200000 / GENERAL_TOTAL)
        self.assertAlmostEqual(d.cost, 1035001)
        self.assertAlmostEqual(d.pnl, 1780499)
        self.assertAlmostEqual(d.pnl_ratio, 1780499 / 1035001)
        self.assertAlmostEqual(d.holding_pnl_total, 811469)
        self.assertAlmostEqual(d.realized_total, 151015)

    def test_assets(self) -> None:
        # symbol: position, held cost, value, pnl, pnl ratio, realized, rebalance, quantity (all TWD)
        expected = {
            "0050": (750, 60001, 75000, 14999, 14999 / 60001, 10000, 43300, 433),
            "MSTR": (10, 45000, 60000, 15000, 1 / 3, 0, 58300, 58300 / 6000),
            "BTC": (1, 900030, 1500000, 599970, 19999 / 30001, 300015, -435300, 0.2902),
            "ETH": (6, 360000, 360000, 0, 0, 30000, 65880, 1.098),
            "ADA": (40000, 300000, 600000, 300000, 1, 0, -387060, 25804),
            "BNB": (2, 36000, 30000, -6000, -1 / 6, -9000, 182940, 12.196),
            "CRO": (50000, 300000, 187500, -112500, -0.375, -180000, 25440, 6784),
        }
        targets = {"0050": 0.04, "MSTR": 0.04, "BTC": 0.36, "ETH": 0.144, "ADA": 0.072, "BNB": 0.072, "CRO": 0.072}
        self.assertEqual(list(self.d.assets), list(expected))
        for symbol, (position, held, value, pnl, pnl_ratio, realized, rebalance, qty) in expected.items():
            with self.subTest(symbol=symbol):
                row = self.d.assets[symbol]
                self.assertAlmostEqual(row.position, position)
                self.assertAlmostEqual(row.held_cost_twd, held)
                self.assertAlmostEqual(row.value_twd, value)
                self.assertAlmostEqual(row.pnl_twd, pnl)
                self.assertAlmostEqual(row.pnl_ratio, pnl_ratio)
                self.assertAlmostEqual(row.realized_twd, realized)
                self.assertAlmostEqual(row.target, targets[symbol])
                self.assertAlmostEqual(row.weight, value / GENERAL_TOTAL)
                self.assertAlmostEqual(row.deviation, value / GENERAL_TOTAL - targets[symbol])
                self.assertAlmostEqual(row.relative_deviation, abs(rebalance) / value)
                self.assertAlmostEqual(row.rebalance_twd, rebalance, places=6)
                self.assertAlmostEqual(row.rebalance_quantity, qty)

    def test_asset_status_and_threshold(self) -> None:
        self.assertEqual(self.d.assets["0050"].judge_ratio, 0.30)
        self.assertEqual(self.d.assets["BTC"].judge_ratio, 0.15)
        # CRO: 25440 / 187500 = 13.6%, at least half of 15% but below it.
        self.assertEqual(self.d.assets["CRO"].status, Status.WATCH)
        for symbol in ("0050", "MSTR", "BTC", "ETH", "ADA", "BNB"):
            self.assertEqual(self.d.assets[symbol].status, Status.OVER, symbol)

    def test_categories(self) -> None:
        # key: value, target, rebalance, held cost, pnl, realized, status
        expected = {
            "cash": (145000, 0.2, 446500, None, None, None, Status.OVER),
            "tw": (75000, 0.04, 43300, 60001, 14999, 10000, Status.OK),
            "us": (60000, 0.04, 58300, 45000, 15000, 0, Status.OK),
            "crypto": (2677500, 0.72, -548100, 1896030, 781470, 141015, Status.OVER),
        }
        self.assertEqual(list(self.d.categories), list(expected))
        for key, (value, target, rebalance, held, pnl, realized, status) in expected.items():
            with self.subTest(category=key):
                row = self.d.categories[key]
                self.assertAlmostEqual(row.value_twd, value)
                self.assertAlmostEqual(row.target, target)
                self.assertAlmostEqual(row.weight, value / GENERAL_TOTAL)
                self.assertAlmostEqual(row.deviation, value / GENERAL_TOTAL - target)
                self.assertAlmostEqual(row.relative_deviation, abs(rebalance) / value)
                self.assertAlmostEqual(row.rebalance_twd, rebalance, places=6)
                self.assertEqual(row.status, status)
                if held is None:
                    self.assertIsNone(row.held_cost_twd)
                    self.assertIsNone(row.pnl_twd)
                    self.assertIsNone(row.pnl_ratio)
                    self.assertIsNone(row.realized_twd)
                else:
                    self.assertAlmostEqual(row.held_cost_twd, held)
                    self.assertAlmostEqual(row.pnl_twd, pnl)
                    self.assertAlmostEqual(row.pnl_ratio, pnl / held)
                    self.assertAlmostEqual(row.realized_twd, realized)

    def test_todos(self) -> None:
        # Deviations: crypto +18.5 pp, cash -15.1 pp, us -2.0 pp, tw -1.5 pp.
        self.assertEqual(self.d.todo_categories, ("crypto", "cash", "us", "tw"))
        self.assertEqual(self.d.todo_assets, ("0050", "MSTR", "BTC", "ETH", "ADA", "BNB"))

    def test_monitor_order(self) -> None:
        self.assertEqual(self.d.categories_by_deviation, ("crypto", "cash", "us", "tw"))
        # Relative deviation / judge ratio: BNB 40.7, ADA 4.30, MSTR 3.24, BTC 1.93, 0050 1.92, ETH 1.22; CRO is WATCH.
        self.assertEqual(self.d.assets_by_severity, ("BNB", "ADA", "MSTR", "BTC", "0050", "ETH", "CRO"))

    def test_band_matches_status(self) -> None:
        assert_band_matches_status(self, self.d)


class SoldOutAndEmptyMstrTest(unittest.TestCase):
    def setUp(self) -> None:
        self.d = calc.compute(SOLD_OUT, SOLD_OUT_PRICES)

    def test_sold_out_0050(self) -> None:
        row = self.d.assets["0050"]
        self.assertEqual(row.position, 0)
        self.assertEqual(row.held_cost_twd, 0)
        self.assertEqual(row.value_twd, 0)
        self.assertEqual(row.pnl_twd, 0)
        self.assertIsNone(row.pnl_ratio)
        self.assertAlmostEqual(row.realized_twd, 344242 - 241959)
        self.assertEqual(row.weight, 0)
        self.assertAlmostEqual(row.deviation, -0.04)
        self.assertIsNone(row.relative_deviation)
        self.assertEqual(row.status, Status.WATCH)
        self.assertAlmostEqual(row.rebalance_twd, 40000)
        self.assertAlmostEqual(row.rebalance_quantity, 40000 / 96.9)

    def test_empty_mstr_block(self) -> None:
        row = self.d.assets["MSTR"]
        self.assertEqual(row.position, 0)
        self.assertEqual(row.held_cost_twd, 0)
        self.assertEqual(row.value_twd, 0)
        self.assertEqual(row.pnl_twd, 0)
        self.assertIsNone(row.pnl_ratio)
        self.assertEqual(row.realized_twd, 0)
        self.assertEqual(row.status, Status.WATCH)
        self.assertAlmostEqual(row.rebalance_quantity, 40000 / (32 * 79.55))
        us = self.d.categories["us"]
        self.assertEqual(us.value_twd, 0)
        self.assertEqual(us.held_cost_twd, 0)
        self.assertIsNone(us.pnl_ratio)

    def test_totals(self) -> None:
        d = self.d
        self.assertAlmostEqual(d.total_assets, 1000000)
        self.assertAlmostEqual(d.investments, 800000)
        # The full 0050 investment stays in cost after the position is sold.
        self.assertAlmostEqual(d.cost, 1009959)
        self.assertAlmostEqual(d.pnl, -209959)
        self.assertAlmostEqual(d.pnl_ratio, -209959 / 1009959)
        self.assertAlmostEqual(d.holding_pnl_total, 32000)
        self.assertAlmostEqual(d.realized_total, 102283)
        self.assertEqual(d.debt_ratio, 0)

    def test_crypto_aggregate_and_status(self) -> None:
        crypto = self.d.categories["crypto"]
        self.assertAlmostEqual(crypto.pnl_twd, 32000)
        self.assertAlmostEqual(crypto.held_cost_twd, 768000)
        self.assertAlmostEqual(crypto.pnl_ratio, 1 / 24)
        self.assertAlmostEqual(crypto.deviation, 0.08)
        self.assertEqual(crypto.status, Status.WATCH)
        self.assertEqual(self.d.categories["cash"].status, Status.OK)
        btc = self.d.assets["BTC"]
        self.assertAlmostEqual(btc.relative_deviation, 0.55)
        self.assertAlmostEqual(btc.rebalance_twd, -440000)
        self.assertAlmostEqual(btc.rebalance_quantity, 0.55)
        for symbol in ("ETH", "ADA", "BNB", "CRO"):
            self.assertEqual(self.d.assets[symbol].status, Status.WATCH, symbol)
        self.assertEqual(self.d.todo_categories, ("crypto", "tw", "us"))
        self.assertEqual(self.d.todo_assets, ("BTC",))


class ZeroTotalAssetsTest(unittest.TestCase):
    def test_ratios_are_none_and_nothing_raises(self) -> None:
        empty = Portfolio(
            trades={},
            bank_twd=0,
            bito_usd=0,
            exchange_usd=0,
            visa_usd=0,
            debt_twd=-1000,
            stocks_cost_twd=0,
            crypto_cost_twd=0,
            targets=TARGETS,
        )
        d = calc.compute(empty, GENERAL_PRICES)
        self.assertEqual(d.total_assets, 0)
        self.assertEqual(d.net_worth, -1000)
        self.assertIsNone(d.debt_ratio)
        self.assertEqual(d.pnl, 0)
        self.assertIsNone(d.pnl_ratio)
        for row in list(d.assets.values()) + list(d.categories.values()):
            with self.subTest(row=getattr(row, "symbol", getattr(row, "key", ""))):
                self.assertIsNone(row.weight)
                self.assertIsNone(row.deviation)
                self.assertIsNone(row.relative_deviation)
                self.assertEqual(row.status, Status.WATCH)
                self.assertEqual(row.rebalance_twd, 0)
        self.assertEqual(d.assets["BTC"].rebalance_quantity, 0)
        self.assertEqual(d.todo_categories, ())
        self.assertEqual(d.todo_assets, ())


class StatusBoundaryTest(unittest.TestCase):
    def test_ok_watch_over(self) -> None:
        def held(amount: float) -> Trade:
            return Trade(bought=amount, buy_cost=amount, sold=0, sell_income=0)

        # Every price is 1 and USD/TWD is 1, so each position is its TWD value; total 1,000,000.
        portfolio = Portfolio(
            trades={
                "0050": held(40000),
                "MSTR": held(53000),
                "BTC": held(360000),
                "ETH": held(200000),
                "ADA": held(74000),
                "BNB": held(78000),
            },
            bank_twd=195000,
            bito_usd=0,
            exchange_usd=0,
            visa_usd=0,
            debt_twd=0,
            stocks_cost_twd=0,
            crypto_cost_twd=0,
            targets=TARGETS,
        )
        prices = dict.fromkeys(GENERAL_PRICES, 1.0)
        d = calc.compute(portfolio, prices)
        self.assertAlmostEqual(d.total_assets, 1000000)
        expected = {
            "0050": Status.OK,  # on target
            "MSTR": Status.WATCH,  # 13000 / 53000 = 24.5%, between 15% and 30%
            "BTC": Status.OK,  # on target
            "ETH": Status.OVER,  # 56000 / 200000 = 28% >= 15%
            "ADA": Status.OK,  # 2000 / 74000 = 2.7% < 7.5%
            "BNB": Status.WATCH,  # 6000 / 78000 = 7.7% >= 7.5%
            "CRO": Status.WATCH,  # no position, so no relative deviation
        }
        self.assertEqual({symbol: row.status for symbol, row in d.assets.items()}, expected)
        # Deviations: cash -0.5 pp, tw 0, us +1.3 pp, crypto -0.8 pp.
        self.assertTrue(all(row.status is Status.OK for row in d.categories.values()))
        self.assertEqual(d.todo_categories, ("us",))
        self.assertEqual(d.todo_assets, ("ETH",))
        self.assertAlmostEqual(d.assets["ETH"].rebalance_twd, -56000)
        self.assertAlmostEqual(d.assets["ETH"].rebalance_quantity, 56000)
        # OVER first, then WATCH with no relative deviation ahead of MSTR 0.82 and BNB 0.51, then OK
        # with ADA 0.18 ahead of 0050 and BTC, which sit on target up to float rounding.
        self.assertEqual(d.assets_by_severity[:5], ("ETH", "CRO", "MSTR", "BNB", "ADA"))
        self.assertEqual(set(d.assets_by_severity[5:]), {"0050", "BTC"})
        assert_band_matches_status(self, d)

    def test_asset_threshold_edges(self) -> None:
        judge = 0.15
        self.assertEqual(calc.asset_status(0.15, judge), Status.OVER)
        self.assertEqual(calc.asset_status(0.1499, judge), Status.WATCH)
        self.assertEqual(calc.asset_status(0.075, judge), Status.WATCH)
        self.assertEqual(calc.asset_status(0.0749, judge), Status.OK)
        self.assertEqual(calc.asset_status(0, judge), Status.OK)
        self.assertEqual(calc.asset_status(None, judge), Status.WATCH)

    def test_category_threshold_edges(self) -> None:
        self.assertEqual(calc.category_status(0.1001), Status.OVER)
        self.assertEqual(calc.category_status(-0.1001), Status.OVER)
        self.assertEqual(calc.category_status(0.10), Status.WATCH)
        self.assertEqual(calc.category_status(-0.0501), Status.WATCH)
        self.assertEqual(calc.category_status(0.05), Status.OK)
        self.assertEqual(calc.category_status(None), Status.WATCH)

    def test_band_edges(self) -> None:
        # BTC targets 36%. Its band is where the relative deviation reaches 15%.
        btc = calc.compute(GENERAL, GENERAL_PRICES).assets["BTC"]
        self.assertAlmostEqual(btc.band_low, 0.36 / 1.15)
        self.assertAlmostEqual(btc.band_high, 0.36 / 0.85)
        for weight, inside in ((btc.band_high * 0.999, True), (btc.band_high * 1.001, False),
                               (btc.band_low * 1.001, True), (btc.band_low * 0.999, False)):
            with self.subTest(weight=weight):
                status = calc.asset_status(abs(weight - 0.36) / weight, 0.15)
                self.assertEqual(status is not Status.OVER, inside)
        cash = calc.compute(GENERAL, GENERAL_PRICES).categories["cash"]
        self.assertAlmostEqual(cash.band_low, 0.10)
        self.assertAlmostEqual(cash.band_high, 0.30)
        self.assertEqual(calc.compute(GENERAL, GENERAL_PRICES).categories["tw"].band_low, 0)


def assert_band_matches_status(test: unittest.TestCase, d: calc.Dashboard) -> None:
    for row in d.assets.values():
        if row.relative_deviation is None:
            continue
        with test.subTest(symbol=row.symbol):
            outside = row.weight <= row.band_low or row.weight >= row.band_high
            test.assertEqual(row.status is Status.OVER, outside)


def pnl_content(banks, bito, visa, bought_0050, cost_0050, sold_0050, crypto_cost) -> str:
    return "\n".join(
        [
            f"var float BANK1_AVAL = {banks[0]}",
            f"var float BANK2_AVAL = {banks[1]}",
            f"var float BANK3_AVAL = {banks[2]}",
            f"var float BANK4_AVAL = {banks[3]}",
            f"var float BITO_AVAL = {bito}",
            f"var float VISA_AVAL = {visa}",
            f"var float _0050_POSITION_BOUGHT = {bought_0050}",
            f"var float _0050_COST = {cost_0050}",
            f"var float _0050_POSITION_SOLD = {sold_0050}",
            "var float ALL_STOCKS_COST = _0050_COST",
            f"var float ALL_CRYPTO_COST = {crypto_cost}",
        ]
    )


def sheet_payload(trades, exchange_usd) -> dict:
    rows = [
        {
            "symbol": symbol,
            "buy_qty": trade.bought,
            "buy_cost": trade.buy_cost,
            "sell_qty": trade.sold,
            "sell_income": trade.sell_income,
        }
        for symbol, trade in trades.items()
        if symbol != "0050"
    ]
    return {"holdings": rows, "usd_balances": [{"exchange": "okx", "usd_balance": exchange_usd}]}


def fake_fetch_market_prices(prices):
    def fetch(symbols, us_symbols):
        quoted = {"0050": prices["0050"], "USD/TWD": prices["USD/TWD"]}
        labels = {}
        for symbol in symbols:
            labels[symbol] = weekly.CRYPTO_PRICE_SOURCE_MAP[symbol][0]
            quoted[labels[symbol]] = prices[symbol]
        for symbol in us_symbols:
            labels[symbol] = f"{symbol}/USD"
            quoted[labels[symbol]] = prices[symbol]
        return quoted, labels, []

    return fetch


class MatchesWeeklySyncTest(unittest.TestCase):
    CASES = {
        "general": (GENERAL, GENERAL_BANKS, GENERAL_PRICES),
        "sold out 0050, empty MSTR": (SOLD_OUT, SOLD_OUT_BANKS, SOLD_OUT_PRICES),
    }

    def test_same_numbers_as_calculate_market_snapshot(self) -> None:
        for name, (portfolio, banks, prices) in self.CASES.items():
            with self.subTest(case=name):
                trade_0050 = portfolio.trades["0050"]
                content = pnl_content(
                    banks,
                    portfolio.bito_usd,
                    portfolio.visa_usd,
                    trade_0050.bought,
                    portfolio.stocks_cost_twd,
                    trade_0050.sold,
                    portfolio.crypto_cost_twd,
                )
                payload = sheet_payload(portfolio.trades, portfolio.exchange_usd)
                with mock.patch.object(weekly, "fetch_market_prices", fake_fetch_market_prices(prices)):
                    snapshot = weekly.calculate_market_snapshot(payload, content)
                d = calc.compute(portfolio, prices)

                self.assertEqual(d.cash, snapshot.cash_twd)
                self.assertEqual(d.categories["crypto"].value_twd, snapshot.total_crypto_assets_twd)
                self.assertEqual(d.categories["us"].value_twd, snapshot.total_us_stocks_assets_twd)
                self.assertEqual(d.total_assets, snapshot.total_assets_twd)
                self.assertEqual(d.cost, snapshot.all_cost_twd)
                self.assertEqual(d.pnl, snapshot.speculation_pnl_twd)
                self.assertEqual(d.pnl_ratio, snapshot.speculation_pnl_ratio)
                self.assertTrue(snapshot.unrealized_pnl_twd)
                for symbol, pnl in snapshot.unrealized_pnl_twd.items():
                    self.assertEqual(d.assets[symbol].pnl_twd, pnl, symbol)


if __name__ == "__main__":
    unittest.main()
