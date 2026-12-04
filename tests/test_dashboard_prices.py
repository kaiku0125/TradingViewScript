import threading
import time
import unittest
from datetime import datetime, timedelta
from typing import Any, Dict, List
from unittest import mock
from urllib.error import HTTPError, URLError

from dashboard import prices
from dashboard.prices import QuoteStatus


START = datetime(2026, 12, 1, 9, 0, tzinfo=prices.TAIPEI_TZ)

# URL fragment -> response, one per quote source.
RESPONSES: Dict[str, Any] = {
    "coinbase.com/v2/prices/BTC-USD": {"data": {"amount": "60000.5"}},
    "coinbase.com/v2/prices/ETH-USD": {"data": {"amount": "1700"}},
    "coinbase.com/v2/prices/CRO-USD": {"data": {"amount": "0.04"}},
    "binance.com/api/v3/ticker/price?symbol=ADAUSDT": {"price": "0.15000000"},
    "binance.com/api/v3/ticker/price?symbol=BNBUSDT": {"price": "560.00000000"},
    "yahoo.com/v8/finance/chart/MSTR": {"chart": {"result": [{"meta": {"regularMarketPrice": 80.25}}]}},
    "yahoo.com/v8/finance/chart/TWD=X": {"chart": {"result": [{"meta": {"regularMarketPrice": 32.8}}]}},
    "mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_0050.tw": {
        "msgArray": [{"z": "-", "y": "96.90", "o": "97.10"}]
    },
    "open.er-api.com/v6/latest/USD": {"rates": {"TWD": 32.9}},
    "kraken.com/0/public/Ticker?pair=XBTUSD": {"error": [], "result": {"XXBTZUSD": {"c": ["60100.0", "0.1"]}}},
    "kraken.com/0/public/Ticker?pair=ETHUSD": {"error": [], "result": {"XETHZUSD": {"c": ["1710.0", "1"]}}},
    "kraken.com/0/public/Ticker?pair=CROUSD": {"error": [], "result": {"CROUSD": {"c": ["0.041", "500"]}}},
    "coingecko.com/api/v3/simple/price": {
        "bitcoin": {"usd": 60200, "usd_24h_change": 2.0},
        "ethereum": {"usd": 1720, "usd_24h_change": -1.0},
        "crypto-com-chain": {"usd": 0.042, "usd_24h_change": 5.0},
    },
}
# Each coin's sources in the order they are tried.
COIN_SOURCES = {
    "BTC": ["coinbase.com/v2/prices/BTC-USD", "kraken.com/0/public/Ticker?pair=XBTUSD"],
    "ETH": ["coinbase.com/v2/prices/ETH-USD", "kraken.com/0/public/Ticker?pair=ETHUSD"],
    "CRO": ["coinbase.com/v2/prices/CRO-USD", "kraken.com/0/public/Ticker?pair=CROUSD"],
}
COINGECKO = "coingecko.com/api/v3/simple/price"
EXPECTED = {
    "BTC": 60000.5,
    "ETH": 1700.0,
    "ADA": 0.15,
    "BNB": 560.0,
    "CRO": 0.04,
    "MSTR": 80.25,
    "0050": 96.9,
    "USD/TWD": 32.8,
}

REFERENCE_RESPONSES: Dict[str, Any] = {
    "exchange.coinbase.com/products/BTC-USD/stats": {"open": "50000.5", "last": "1"},
    # Hourly candles with the 02:00 one missing; the current candle starts at 1_000_000 + 30 hours.
    "kraken.com/0/public/OHLC?pair=XBTUSD": {
        "error": [],
        "result": {
            "XXBTZUSD": [[1_000_000 + hour * 3600, str(50000 + hour), "0", "0", "0", "0", "0", 0] for hour in range(31) if hour != 2],
            "last": 1_000_000 + 30 * 3600,
        },
    },
    "binance.com/api/v3/ticker/24hr?symbol=ADAUSDT": {"openPrice": "0.20000000", "lastPrice": "1"},
    "yahoo.com/v8/finance/chart/MSTR": {
        "chart": {"result": [{"meta": {"regularMarketPrice": 80.25, "chartPreviousClose": 64.2}}]}
    },
    "mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_0050.tw": {
        "msgArray": [{"z": "102.0", "y": "96.90", "o": "97.10"}]
    },
}


class FakeNetwork:
    def __init__(self) -> None:
        self.failing: List[str] = []
        self.now = START
        self.asked: List[str] = []

    def fetch(self, url: str) -> Any:
        matches = [fragment for fragment in RESPONSES if fragment in url]
        if len(matches) != 1:
            raise AssertionError(f"unexpected url {url}")
        self.asked.append(matches[0])
        if matches[0] in self.failing:
            raise URLError("down")
        return RESPONSES[matches[0]]

    def feed(self) -> prices.PriceFeed:
        return prices.PriceFeed(fetch=self.fetch, now=lambda: self.now)


class PriceFeedTest(unittest.TestCase):
    def setUp(self) -> None:
        self.network = FakeNetwork()
        self.feed = self.network.feed()

    def test_all_sources_succeed(self) -> None:
        quotes = self.feed.refresh()

        self.assertEqual({key: quote.value for key, quote in quotes.items()}, EXPECTED)
        for key, quote in quotes.items():
            self.assertEqual((quote.status, quote.fetched_at, quote.error), (QuoteStatus.FRESH, START, None), key)

    def test_failed_source_keeps_its_last_value(self) -> None:
        self.feed.refresh()
        self.network.now = START + timedelta(minutes=1)
        self.network.failing = COIN_SOURCES["ETH"] + [COINGECKO]

        quotes = self.feed.refresh()

        self.assertEqual(quotes["ETH"].status, QuoteStatus.STALE)
        self.assertEqual(quotes["ETH"].value, 1700.0)
        self.assertEqual(quotes["ETH"].fetched_at, START)
        self.assertIn("down", quotes["ETH"].error)
        self.assertEqual(quotes["BTC"].status, QuoteStatus.FRESH)
        self.assertEqual(quotes["BTC"].fetched_at, self.network.now)

    def test_recovered_source_is_fresh_again(self) -> None:
        self.feed.refresh()
        self.network.failing = COIN_SOURCES["ETH"] + [COINGECKO]
        self.feed.refresh()
        self.network.failing = []
        self.network.now = START + timedelta(minutes=2)

        quote = self.feed.refresh()["ETH"]

        self.assertEqual((quote.status, quote.value, quote.fetched_at), (QuoteStatus.FRESH, 1700.0, self.network.now))

    def test_yahoo_rate_failure_falls_back_to_the_daily_rate(self) -> None:
        self.network.failing = ["yahoo.com/v8/finance/chart/TWD=X"]

        quote = self.feed.refresh()["USD/TWD"]

        self.assertEqual((quote.status, quote.value), (QuoteStatus.FRESH, 32.9))

    def test_first_round_failure_has_no_value(self) -> None:
        self.network.failing = ["yahoo.com/v8/finance/chart/MSTR"]

        quotes = self.feed.refresh()

        self.assertEqual(quotes["MSTR"].status, QuoteStatus.MISSING)
        self.assertIsNone(quotes["MSTR"].value)
        self.assertIsNone(quotes["MSTR"].fetched_at)
        self.assertEqual(quotes["BTC"].status, QuoteStatus.FRESH)

    def test_both_rate_sources_failing_on_the_first_round_has_no_value(self) -> None:
        self.network.failing = ["yahoo.com/v8/finance/chart/TWD=X", "open.er-api.com/v6/latest/USD"]

        quote = self.feed.refresh()["USD/TWD"]

        self.assertEqual((quote.status, quote.value), (QuoteStatus.MISSING, None))

    def test_malformed_or_zero_price_counts_as_a_failure(self) -> None:
        def fetch(url: str) -> Any:
            if "BNBUSDT" in url:
                return {"price": "0"}
            if "BTC-USD" in url:
                return {"data": {}}
            return self.network.fetch(url)

        quotes = prices.PriceFeed(fetch=fetch, now=lambda: START).refresh()

        self.assertEqual(quotes["BNB"].status, QuoteStatus.MISSING)
        # Coinbase's malformed BTC answer counts as a failure, so Kraken's price is used.
        self.assertEqual((quotes["BTC"].status, quotes["BTC"].value), (QuoteStatus.FRESH, 60100.0))
        self.assertEqual(quotes["ETH"].status, QuoteStatus.FRESH)

    def test_round_fetches_together_and_stops_at_the_timeout(self) -> None:
        hung = threading.Event()
        self.addCleanup(hung.set)

        def fetch(url: str) -> Any:
            if "BTC-USD" in url:
                hung.wait(5)
            time.sleep(0.1)
            return self.network.fetch(url)

        feed = prices.PriceFeed(fetch=fetch, now=lambda: START, round_timeout=0.5)
        started = time.monotonic()
        quotes = feed.refresh()
        elapsed = time.monotonic() - started

        # Eight sleeping fetches one after another would take 0.8 s.
        self.assertLess(elapsed, 0.75)
        self.assertEqual(quotes["BTC"].status, QuoteStatus.MISSING)
        self.assertIn("TimeoutError", quotes["BTC"].error)
        fresh = {key for key, quote in quotes.items() if quote.status is QuoteStatus.FRESH}
        self.assertEqual(fresh, set(EXPECTED) - {"BTC"})

    def test_blocked_coinbase_falls_back_to_kraken(self) -> None:
        self.network.failing = [sources[0] for sources in COIN_SOURCES.values()]

        quotes = self.feed.refresh()

        self.assertEqual({key: quotes[key].value for key in COIN_SOURCES}, {"BTC": 60100.0, "ETH": 1710.0, "CRO": 0.041})
        self.assertTrue(all(quotes[key].status is QuoteStatus.FRESH for key in COIN_SOURCES))
        self.assertNotIn(COINGECKO, self.network.asked)

    def test_coinbase_and_kraken_both_down_falls_back_to_one_coingecko_request(self) -> None:
        self.network.failing = [source for sources in COIN_SOURCES.values() for source in sources]

        quotes = self.feed.refresh()

        self.assertEqual({key: quotes[key].value for key in COIN_SOURCES}, {"BTC": 60200.0, "ETH": 1720.0, "CRO": 0.042})
        self.assertEqual(self.network.asked.count(COINGECKO), 1)

    def test_every_coin_source_failing_reports_all_three(self) -> None:
        self.network.failing = COIN_SOURCES["CRO"] + [COINGECKO]

        quote = self.feed.refresh()["CRO"]

        self.assertEqual(quote.status, QuoteStatus.MISSING)
        self.assertEqual(quote.error.count("down"), 3)
        self.assertEqual(self.network.asked.count(COINGECKO), 1)


class FetchJsonTest(unittest.TestCase):
    def test_sends_only_the_short_user_agent(self) -> None:
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"price": "1"}'
        with mock.patch.object(prices, "urlopen", return_value=response) as urlopen:
            self.assertEqual(prices.fetch_json("https://example.invalid/x"), {"price": "1"})

        request = urlopen.call_args.args[0]
        self.assertEqual(request.header_items(), [("User-agent", "Mozilla/5.0")])

    def test_http_error_propagates_to_the_feed(self) -> None:
        error = HTTPError("https://example.invalid", 429, "Too Many Requests", None, None)
        with mock.patch.object(prices, "urlopen", side_effect=error):
            quotes = prices.PriceFeed(now=lambda: START).refresh()

        self.assertTrue(all(quote.status == QuoteStatus.MISSING for quote in quotes.values()))
        self.assertIn("429", quotes["MSTR"].error)


class ReferenceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.responses = {**RESPONSES, **REFERENCE_RESPONSES}
        self.failing: List[str] = []
        references = {key: prices.REFERENCE_READERS[key] for key in ("BTC", "ADA", "MSTR", "0050")}
        self.feed = prices.PriceFeed(fetch=self.fetch, now=lambda: START, references=references)

    def fetch(self, url: str) -> Any:
        fragment = max((fragment for fragment in self.responses if fragment in url), key=len)
        if fragment in self.failing:
            raise URLError("down")
        return self.responses[fragment]

    def test_change_is_the_move_from_the_reference_price(self) -> None:
        quotes = self.feed.refresh()

        self.assertAlmostEqual(quotes["BTC"].change, 60000.5 / 50000.5 - 1)  # price 24 hours ago
        self.assertAlmostEqual(quotes["ADA"].change, 0.15 / 0.20 - 1)  # price 24 hours ago
        self.assertAlmostEqual(quotes["MSTR"].change, 80.25 / 64.2 - 1)  # previous close
        self.assertAlmostEqual(quotes["0050"].change, 102.0 / 96.9 - 1)  # previous close
        self.assertIsNone(quotes["ETH"].change)  # no reference reader given

    def test_failed_reference_leaves_the_quote_fresh_without_a_change(self) -> None:
        self.failing = ["exchange.coinbase.com/products/BTC-USD/stats", "kraken.com/0/public/OHLC?pair=XBTUSD", COINGECKO]

        quote = self.feed.refresh()["BTC"]

        self.assertEqual((quote.status, quote.value, quote.change), (QuoteStatus.FRESH, 60000.5, None))

    def test_stale_quote_keeps_its_last_change(self) -> None:
        first = self.feed.refresh()["BTC"]
        self.failing = COIN_SOURCES["BTC"] + [COINGECKO]

        quote = self.feed.refresh()["BTC"]

        self.assertEqual((quote.status, quote.change), (QuoteStatus.STALE, first.change))

    def test_kraken_reference_opens_a_day_before_the_current_candle(self) -> None:
        self.failing = ["exchange.coinbase.com/products/BTC-USD/stats"]

        quote = self.feed.refresh()["BTC"]

        self.assertAlmostEqual(quote.change, 60000.5 / 50006 - 1)  # the candle 24 hours before hour 30

    def test_kraken_reference_skips_back_over_a_missing_candle(self) -> None:
        candles = self.responses["kraken.com/0/public/OHLC?pair=XBTUSD"]["result"]["XXBTZUSD"]
        self.responses["kraken.com/0/public/OHLC?pair=XBTUSD"]["result"]["XXBTZUSD"] = [c for c in candles if c[0] < 1_000_000 + 3 * 3600] + [[1_000_000 + 26 * 3600, "1", "0", "0", "0", "0", "0", 0]]

        self.assertEqual(prices.kraken_day_ago("BTC")(self.fetch), 50001.0)  # 02:00 is missing, so 01:00

    def test_coingecko_reference_undoes_the_24_hour_change(self) -> None:
        self.assertAlmostEqual(prices.coingecko_day_ago("ETH")(self.fetch), 1720 / 0.99)

    def test_feed_without_references_reports_no_change(self) -> None:
        quotes = prices.PriceFeed(fetch=self.fetch, now=lambda: START).refresh()

        self.assertEqual({quote.change for quote in quotes.values()}, {None})


if __name__ == "__main__":
    unittest.main()
