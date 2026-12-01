#!/usr/bin/env python3
"""Check that PNLRebalance is still readable by the sync scripts.

It runs the sync scripts' own parsers against the file, offline, and reports
what would make the next sync fail. It cannot tell whether the Pine compiles
or whether the dashboard looks right; that still needs TradingView.
"""

import sys
from pathlib import Path
from typing import List

import update_pnl_history as pnl_history
from holdings import update_holdings_pine as holdings_sync
from pine_constants import parse_numeric_constant


DEFAULT_PNL_FILE = Path(__file__).resolve().parent / "PNLRebalance"
EXPECTED_CRYPTO_SYMBOLS = ["BTC", "ETH", "ADA", "BNB", "CRO"]
# Constants the weekly sync reads through parse_numeric_constant (weekly.SYNC_FILE_CONSTANTS).
WEEKLY_SYNC_CONSTANTS = (
    "BANK1_AVAL",
    "BANK2_AVAL",
    "BANK3_AVAL",
    "BANK4_AVAL",
    "BITO_AVAL",
    "VISA_AVAL",
    "DEBT",
    "ALL_STOCKS_COST",
    "ALL_CRYPTO_COST",
    "_0050_POSITION_BOUGHT",
    "_0050_COST",
    "_0050_POSITION_SOLD",
    "_0050_INCOME",
    "CASH_RATIO",
    "SPECULATION_RATIO",
    "CRYPTO_RATIO",
    "TW_STOCKS_RATIO",
    "US_STOCKS_RATIO",
    "_0050_RATIO",
    "MSTR_RATIO",
    "BTC_CRYPTO_RATIO",
    "ETH_CRYPTO_RATIO",
    "ADA_CRYPTO_RATIO",
    "BNB_CRYPTO_RATIO",
    "CRO_CRYPTO_RATIO",
)


def marker_pairs() -> List[tuple[str, str]]:
    pairs = [(spec.start_marker, spec.end_marker) for spec in holdings_sync.HOLDINGS_MARKETS.values()]
    pairs.append((holdings_sync.USD_BLOCK_START, holdings_sync.USD_BLOCK_END))
    pairs.append((holdings_sync.CASH_LIABILITY_BLOCK_START, holdings_sync.CASH_LIABILITY_BLOCK_END))
    return pairs


def check_markers(content: str) -> List[str]:
    problems = []
    lines = [line.strip() for line in content.splitlines()]
    for start_marker, end_marker in marker_pairs():
        for marker in (start_marker, end_marker):
            count = lines.count(marker)
            if count != 1:
                problems.append(f"marker `{marker}` appears {count} times, expected 1")
        if lines.count(start_marker) == 1 and lines.count(end_marker) == 1:
            if lines.index(end_marker) < lines.index(start_marker):
                problems.append(f"marker `{end_marker}` comes before `{start_marker}`")
    return problems


def check_holdings(content: str) -> List[str]:
    try:
        holdings = holdings_sync.parse_existing_holdings(content)
    except Exception as error:
        return [f"holdings arrays cannot be parsed: {error}"]

    problems = []
    crypto = [item["symbol"] for item in holdings if item["market"] == holdings_sync.CRYPTO_MARKET]
    if crypto != EXPECTED_CRYPTO_SYMBOLS:
        problems.append(f"crypto symbols are {crypto}, expected {EXPECTED_CRYPTO_SYMBOLS}")
    us_stocks = [item["symbol"] for item in holdings if item["market"] == holdings_sync.US_MARKET]
    if us_stocks not in ([], list(holdings_sync.US_STOCK_SYMBOLS)):
        problems.append(f"US stock symbols are {us_stocks}, expected [] or {list(holdings_sync.US_STOCK_SYMBOLS)}")
    return problems


def check_balances(content: str) -> List[str]:
    problems = []
    for label, parser in (
        ("exchange usd block", holdings_sync.parse_existing_usd),
        ("cash / liability block", holdings_sync.parse_existing_cash_liability),
    ):
        try:
            parser(content)
        except Exception as error:
            problems.append(f"{label} cannot be parsed: {error}")
    return problems


def check_weekly_constants(content: str) -> List[str]:
    problems = []
    for name in WEEKLY_SYNC_CONSTANTS:
        try:
            parse_numeric_constant(content, name)
        except Exception as error:
            problems.append(f"`var float {name}` cannot be read by the weekly sync: {error}")
    return problems


def check_history(content: str) -> List[str]:
    lines = content.splitlines()
    try:
        start_index, end_index = pnl_history.find_history_block(lines)
        pnl_history.parse_history_entries(lines, start_index, end_index)
    except Exception as error:
        return [f"rdArray history block cannot be read: {error}"]
    return []


def check_content(content: str) -> List[str]:
    problems: List[str] = []
    for check in (check_markers, check_holdings, check_balances, check_weekly_constants, check_history):
        problems.extend(check(content))
    return problems


def main(argv: List[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else DEFAULT_PNL_FILE
    problems = check_content(path.read_text(encoding="utf-8"))
    if problems:
        print(f"{path}: {len(problems)} problem(s) would break the sync scripts", file=sys.stderr)
        for problem in problems:
            print(f"- {problem}", file=sys.stderr)
        return 1
    print(f"{path}: OK, the sync scripts can read it")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
