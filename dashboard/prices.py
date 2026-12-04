"""Fetch the dashboard's eight quotes, each on its own and all at once.

A quote that fails keeps its last good value, marked stale, so one slow or
blocked source never blanks the others. A round waits at most
``round_timeout`` seconds; a quote still unanswered by then counts as failed.

A feed given ``references`` also reports each quote's move against a reference
price: the previous close for 0050, MSTR and USD/TWD, the price 24 hours ago for
the coins. A reference that fails only leaves that move empty.

BTC, ETH and CRO come from Coinbase, then Kraken, then CoinGecko: the first that answers.
CoinGecko is asked once for all three coins and the answer shared, because its free API
refuses more than a handful of calls a minute.
"""

import json
import math
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Mapping, Optional
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo


# Yahoo answers HTTP 429 to Python's default User-Agent and also to a longer browser header set.
REQUEST_HEADERS = {"User-Agent": "Mozilla/5.0"}
REQUEST_TIMEOUT_SECONDS = 10
TAIPEI_TZ = ZoneInfo("Asia/Taipei")

COINBASE_URL = "https://api.coinbase.com/v2/prices/{symbol}-USD/spot"
BINANCE_URL = "https://api.binance.com/api/v3/ticker/price?symbol={symbol}USDT"
YAHOO_CHART_URL = "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range=1d&interval=1d"
TWSE_0050_URL = "https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_0050.tw&json=1&delay=0"
ER_API_USD_URL = "https://open.er-api.com/v6/latest/USD"
COINBASE_STATS_URL = "https://api.exchange.coinbase.com/products/{symbol}-USD/stats"
BINANCE_DAY_URL = "https://api.binance.com/api/v3/ticker/24hr?symbol={symbol}USDT"
KRAKEN_TICKER_URL = "https://api.kraken.com/0/public/Ticker?pair={pair}"
KRAKEN_HOURLY_URL = "https://api.kraken.com/0/public/OHLC?pair={pair}&interval=60"
COINGECKO_URL = "https://api.coingecko.com/api/v3/simple/price?ids=bitcoin,ethereum,crypto-com-chain&vs_currencies=usd&include_24hr_change=true"
COINGECKO_REUSE_SECONDS = 30

# Coinbase symbol -> Kraken pair and CoinGecko id, the coins' fallbacks in that order.
KRAKEN_PAIRS = {"BTC": "XBTUSD", "ETH": "ETHUSD", "CRO": "CROUSD"}
COINGECKO_IDS = {"BTC": "bitcoin", "ETH": "ethereum", "CRO": "crypto-com-chain"}

FetchJson = Callable[[str], Any]


def fetch_json(url: str) -> Any:
    with urlopen(Request(url, headers=REQUEST_HEADERS), timeout=REQUEST_TIMEOUT_SECONDS) as response:
        return json.loads(response.read().decode("utf-8"))


def positive_price(value: Any) -> float:
    price = float(value)
    if not math.isfinite(price) or price <= 0:
        raise ValueError(f"not a usable price: {value!r}")
    return price


def coinbase(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(fetch(COINBASE_URL.format(symbol=symbol))["data"]["amount"])


def binance(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(fetch(BINANCE_URL.format(symbol=symbol))["price"])


def yahoo(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(
        fetch(YAHOO_CHART_URL.format(symbol=symbol))["chart"]["result"][0]["meta"]["regularMarketPrice"]
    )


def kraken_result(fetch: FetchJson, url: str) -> Any:
    body = fetch(url)
    if body.get("error"):
        raise ValueError(f"Kraken: {body['error']}")
    # The result is keyed by Kraken's own pair name (XBTUSD comes back as XXBTZUSD), next to "last".
    return next(value for key, value in body["result"].items() if key != "last")


def kraken(symbol: str) -> Callable[[FetchJson], float]:
    # c is the last trade: [price, volume].
    return lambda fetch: positive_price(kraken_result(fetch, KRAKEN_TICKER_URL.format(pair=KRAKEN_PAIRS[symbol]))["c"][0])


class CoinGecko:
    """One CoinGecko answer for all three coins, shared for a while.

    The free API answers HTTP 429 after a handful of calls a minute, and a round asks it for
    up to three prices and three references at once. A failure is shared the same way, so a
    refused round does not ask again six times.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._last: Optional[tuple] = None  # (fetch, monotonic time, body or exception)

    def coin(self, fetch: FetchJson, symbol: str) -> Mapping[str, float]:
        with self._lock:
            if self._last is None or self._last[0] != fetch or time.monotonic() - self._last[1] > COINGECKO_REUSE_SECONDS:
                try:
                    answer: Any = fetch(COINGECKO_URL)
                except Exception as error:
                    answer = error
                self._last = (fetch, time.monotonic(), answer)
            answer = self._last[2]
        if isinstance(answer, Exception):
            raise answer
        return answer[COINGECKO_IDS[symbol]]


COINGECKO = CoinGecko()


def coingecko(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(COINGECKO.coin(fetch, symbol)["usd"])


def twse_0050(fetch: FetchJson) -> float:
    rows = fetch(TWSE_0050_URL).get("msgArray") or []
    if not rows:
        raise ValueError("TWSE response missing msgArray for 0050")
    # z is the last trade and reads "-" between trades; fall back to yesterday's close, then the day's open/high/low.
    for field in ("z", "y", "o", "h", "l"):
        try:
            return positive_price(rows[0].get(field))
        except (TypeError, ValueError):
            continue
    raise ValueError("Could not find a valid float for 0050")


def er_api_usd_twd(fetch: FetchJson) -> float:
    return positive_price(fetch(ER_API_USD_URL)["rates"]["TWD"])


def first_success(*readers: Callable[[FetchJson], float]) -> Callable[[FetchJson], float]:
    def read(fetch: FetchJson) -> float:
        errors: List[str] = []
        for reader in readers:
            try:
                return reader(fetch)
            except Exception as error:
                errors.append(f"{type(error).__name__}: {error}")
        raise ValueError("; ".join(errors))

    return read


# Quote key -> reader. Coins and MSTR are in USD (ADA and BNB in USDT), 0050 in TWD.
QUOTE_READERS: Dict[str, Callable[[FetchJson], float]] = {
    # Coinbase first; Kraken and then CoinGecko only when it fails (some networks block Coinbase).
    "BTC": first_success(coinbase("BTC"), kraken("BTC"), coingecko("BTC")),
    "ETH": first_success(coinbase("ETH"), kraken("ETH"), coingecko("ETH")),
    "ADA": binance("ADA"),
    "BNB": binance("BNB"),
    "CRO": first_success(coinbase("CRO"), kraken("CRO"), coingecko("CRO")),
    "MSTR": yahoo("MSTR"),
    "0050": twse_0050,
    # Yahoo is live; open.er-api.com updates once a day.
    "USD/TWD": first_success(yahoo("TWD=X"), er_api_usd_twd),
}


def coinbase_day_ago(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(fetch(COINBASE_STATS_URL.format(symbol=symbol))["open"])


def kraken_day_ago(symbol: str) -> Callable[[FetchJson], float]:
    # Hourly candles [time, open, ...], oldest first, the last one still open. The open of the candle
    # that starts 24 hours before the current one is the price within an hour of 24 hours ago.
    def read(fetch: FetchJson) -> float:
        candles = kraken_result(fetch, KRAKEN_HOURLY_URL.format(pair=KRAKEN_PAIRS[symbol]))
        start = candles[-1][0] - 86_400
        return positive_price(next(candle[1] for candle in reversed(candles) if candle[0] <= start))

    return read


def coingecko_day_ago(symbol: str) -> Callable[[FetchJson], float]:
    def read(fetch: FetchJson) -> float:
        quote = COINGECKO.coin(fetch, symbol)
        return positive_price(quote["usd"] / (1 + quote["usd_24h_change"] / 100))

    return read


def binance_day_ago(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(fetch(BINANCE_DAY_URL.format(symbol=symbol))["openPrice"])


def yahoo_previous_close(symbol: str) -> Callable[[FetchJson], float]:
    return lambda fetch: positive_price(
        fetch(YAHOO_CHART_URL.format(symbol=symbol))["chart"]["result"][0]["meta"]["chartPreviousClose"]
    )


def twse_0050_previous_close(fetch: FetchJson) -> float:
    return positive_price(fetch(TWSE_0050_URL)["msgArray"][0]["y"])


# Quote key -> reader of the price its move is measured from.
REFERENCE_READERS: Dict[str, Callable[[FetchJson], float]] = {
    "BTC": first_success(coinbase_day_ago("BTC"), kraken_day_ago("BTC"), coingecko_day_ago("BTC")),
    "ETH": first_success(coinbase_day_ago("ETH"), kraken_day_ago("ETH"), coingecko_day_ago("ETH")),
    "ADA": binance_day_ago("ADA"),
    "BNB": binance_day_ago("BNB"),
    "CRO": first_success(coinbase_day_ago("CRO"), kraken_day_ago("CRO"), coingecko_day_ago("CRO")),
    "MSTR": yahoo_previous_close("MSTR"),
    "0050": twse_0050_previous_close,
    "USD/TWD": yahoo_previous_close("TWD=X"),
}


class QuoteStatus(str, Enum):
    FRESH = "fresh"  # fetched in the latest round
    STALE = "stale"  # the latest round failed; value and time are from the last success
    MISSING = "missing"  # no round has succeeded yet


@dataclass(frozen=True)
class Quote:
    status: QuoteStatus
    value: Optional[float]  # None only when MISSING
    fetched_at: Optional[datetime]  # time of the last success; None only when MISSING
    error: Optional[str]  # why the latest round failed; None when FRESH
    change: Optional[float] = None  # value / reference - 1 as of the last success; None without a reference


class PriceFeed:
    def __init__(
        self,
        fetch: FetchJson = fetch_json,
        now: Callable[[], datetime] = lambda: datetime.now(TAIPEI_TZ),
        round_timeout: float = REQUEST_TIMEOUT_SECONDS,
        references: Optional[Mapping[str, Callable[[FetchJson], float]]] = None,
    ):
        self._fetch = fetch
        self._now = now
        self._round_timeout = round_timeout
        self._references = dict(references or {})
        self._quotes: Dict[str, Quote] = {
            key: Quote(QuoteStatus.MISSING, None, None, None) for key in QUOTE_READERS
        }

    def refresh(self) -> Dict[str, Quote]:
        """Run one round over every quote and return the resulting quotes, keyed like QUOTE_READERS."""
        executor = ThreadPoolExecutor(max_workers=len(QUOTE_READERS) + len(self._references))
        futures = {key: executor.submit(read, self._fetch) for key, read in QUOTE_READERS.items()}
        references = {key: executor.submit(read, self._fetch) for key, read in self._references.items()}
        done, _ = wait([*futures.values(), *references.values()], timeout=self._round_timeout)
        # A hung fetch keeps its thread until urlopen gives up; the round does not wait for it.
        executor.shutdown(wait=False)
        quotes: Dict[str, Quote] = {}
        for key, future in futures.items():
            if future not in done:
                error: Optional[BaseException] = TimeoutError(f"no answer within {self._round_timeout:g}s")
            else:
                error = future.exception()
            if error is None:
                reference = references.get(key)
                change = None
                if reference in done and reference.exception() is None:
                    change = future.result() / reference.result() - 1
                quotes[key] = Quote(QuoteStatus.FRESH, future.result(), self._now(), None, change)
            else:
                previous = self._quotes[key]
                status = QuoteStatus.MISSING if previous.value is None else QuoteStatus.STALE
                quotes[key] = Quote(
                    status, previous.value, previous.fetched_at, f"{type(error).__name__}: {error}", previous.change
                )
        self._quotes = quotes
        return dict(quotes)
