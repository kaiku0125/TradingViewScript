"""Read the dashboard's raw data out of PNLRebalance.

The sync scripts' own parsers do the reading, so the dashboard accepts exactly
what the weekly sync accepts and reports problems in the same words as
check_pnl_rebalance.py.
"""

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Dict, List

import check_pnl_rebalance as check
import update_pnl_history as pnl_history
from holdings import update_holdings_pine as holdings_sync
from pine_constants import parse_numeric_constant


# Symbol -> prefix of its `{prefix}_POSITION_BOUGHT` / `_COST` / `_POSITION_SOLD` / `_INCOME` constants.
# 0050 is in TWD; MSTR and the coins are in USD.
ASSET_CONSTANT_PREFIXES = {
    "0050": "_0050",
    "MSTR": "MSTR",
    "BTC": "BTC",
    "ETH": "ETH",
    "ADA": "ADA",
    "BNB": "BNB",
    "CRO": "CRO",
}
ASSET_TOTAL_SUFFIXES = {
    "buy_qty": "POSITION_BOUGHT",
    "buy_cost": "COST",
    "sell_qty": "POSITION_SOLD",
    "sell_income": "INCOME",
}
# Category key (GLOSSARY.md) -> its target ratio constant, in percent.
# speculation is the parent of tw / us / crypto.
CATEGORY_RATIO_CONSTANTS = {
    "cash": "CASH_RATIO",
    "speculation": "SPECULATION_RATIO",
    "crypto": "CRYPTO_RATIO",
    "tw": "TW_STOCKS_RATIO",
    "us": "US_STOCKS_RATIO",
}
# Symbol -> its target ratio constant, in percent of its own category.
ASSET_RATIO_CONSTANTS = {
    "0050": "_0050_RATIO",
    "MSTR": "MSTR_RATIO",
    "BTC": "BTC_CRYPTO_RATIO",
    "ETH": "ETH_CRYPTO_RATIO",
    "ADA": "ADA_CRYPTO_RATIO",
    "BNB": "BNB_CRYPTO_RATIO",
    "CRO": "CRO_CRYPTO_RATIO",
}
COST_CONSTANTS = ("ALL_STOCKS_COST", "ALL_CRYPTO_COST")
BANK_CONSTANTS = ("BANK1_AVAL", "BANK2_AVAL", "BANK3_AVAL", "BANK4_AVAL")
HOLDINGS_LOOKUP = re.compile(r"(?:array\.get|usStockValue)\(\s*(\w+)\s*,\s*IDX_(\w+)\s*\)")


@dataclass(frozen=True)
class AssetTotals:
    buy_qty: float
    buy_cost: float
    sell_qty: float
    sell_income: float


@dataclass(frozen=True)
class PnlRecord:
    day: date
    pnl_twd: float


@dataclass(frozen=True)
class SourceData:
    assets: Dict[str, AssetTotals]  # keyed and ordered like ASSET_CONSTANT_PREFIXES
    bank_twd: Dict[str, float]  # BANK1_AVAL .. BANK4_AVAL
    bito_usd: float
    exchange_usd: Dict[str, float]  # keyed by exchange, as in holdings_sync.USD_EXCHANGE_MAP
    visa_usd: float
    debt_twd: float  # negative
    all_stocks_cost_twd: float
    all_crypto_cost_twd: float
    category_ratios: Dict[str, float]  # keyed like CATEGORY_RATIO_CONSTANTS, percent
    asset_ratios: Dict[str, float]  # keyed like ASSET_RATIO_CONSTANTS, percent of the category
    history: List[PnlRecord]  # in file order


class SourceError(ValueError):
    def __init__(self, problems: List[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


def inline_holdings_lookups(content: str, holdings: List[Dict]) -> str:
    """Replace `array.get(buyQtys, IDX_BTC)` style lookups with their values.

    parse_numeric_constant only evaluates arithmetic, so constants such as
    `BTC_COST = MANUAL_BTC_COST + PIONEX_BTC_COST` resolve once the array
    reads underneath them are plain numbers. A symbol missing from its block
    reads as 0, which is what usStockValue does for an empty US block.
    """
    fields = {
        spec.var_name(base): (market, field)
        for market, spec in holdings_sync.HOLDINGS_MARKETS.items()
        for base, _, field in holdings_sync.HOLDINGS_ARRAYS
        if field != "symbol"
    }
    values = {(item["market"], item["symbol"]): item for item in holdings}

    def replace(match: "re.Match[str]") -> str:
        array_name, symbol = match.groups()
        if array_name not in fields:
            return match.group(0)
        market, field = fields[array_name]
        item = values.get((market, symbol))
        value = float(item[field]) if item else 0.0
        return f"({value!r})"

    return HOLDINGS_LOOKUP.sub(replace, content)


def read_constants(content: str, names: List[str]) -> Dict[str, float]:
    constants: Dict[str, float] = {}
    problems: List[str] = []
    for name in names:
        try:
            constants[name] = parse_numeric_constant(content, name)
        except Exception as error:
            problems.append(f"`var float {name}` cannot be read by the weekly sync: {error}")
    if problems:
        raise SourceError(problems)
    return constants


def read_history(content: str) -> List[PnlRecord]:
    lines = content.splitlines()
    try:
        start_index, end_index = pnl_history.find_history_block(lines)
        entries = pnl_history.parse_history_entries(lines, start_index, end_index)
        return [PnlRecord(date(entry.year, entry.month, entry.day), float(entry.value_text)) for entry in entries]
    except Exception as error:
        raise SourceError([f"rdArray history block cannot be read: {error}"]) from error


def parse_source(content: str) -> SourceData:
    problems = check.check_content(content)
    if problems:
        raise SourceError(problems)

    holdings = holdings_sync.parse_existing_holdings(content)
    cash_liability = holdings_sync.parse_existing_cash_liability(content)
    asset_constants = {
        symbol: {field: f"{prefix}_{suffix}" for field, suffix in ASSET_TOTAL_SUFFIXES.items()}
        for symbol, prefix in ASSET_CONSTANT_PREFIXES.items()
    }
    constants = read_constants(
        inline_holdings_lookups(content, holdings),
        [name for names in asset_constants.values() for name in names.values()]
        + list(CATEGORY_RATIO_CONSTANTS.values())
        + list(ASSET_RATIO_CONSTANTS.values())
        + list(COST_CONSTANTS),
    )

    return SourceData(
        assets={
            symbol: AssetTotals(**{field: constants[name] for field, name in names.items()})
            for symbol, names in asset_constants.items()
        },
        bank_twd={name: cash_liability[name] for name in BANK_CONSTANTS},
        bito_usd=cash_liability["BITO_AVAL"],
        exchange_usd=holdings_sync.parse_existing_usd(content),
        visa_usd=cash_liability["VISA_AVAL"],
        debt_twd=cash_liability["DEBT"],
        all_stocks_cost_twd=constants["ALL_STOCKS_COST"],
        all_crypto_cost_twd=constants["ALL_CRYPTO_COST"],
        category_ratios={key: constants[name] for key, name in CATEGORY_RATIO_CONSTANTS.items()},
        asset_ratios={symbol: constants[name] for symbol, name in ASSET_RATIO_CONSTANTS.items()},
        history=read_history(content),
    )


def load_source(path: Path) -> SourceData:
    return parse_source(Path(path).read_text(encoding="utf-8"))
