"""One dashboard record per day, kept in ``generated/daily_records.json``.

PNLRebalance keeps the weekly pnl records the sync writes on Mondays. The days between
them live here, written by the web dashboard and never by the sync (ADR 0008).

The file is a JSON list sorted by date, one object per Asia/Taipei day:
``{date, recorded_at, pnl_twd, pnl_ratio, total_assets_twd, net_worth_twd, debt_twd,
cost_twd, usd_twd, weights}``. ``weights`` is ``{category: weight}`` keyed like
``calc.CATEGORIES``. ``recorded_at`` is when those values were first computed: a later
round with the same values keeps the stored record and does not rewrite the file.

Only the main clone records. A worktree has ``.git`` as a file and the main clone has it
as a directory, so ``records_path`` gives a worktree no file and its previews never write.
"""

import json
import os
import tempfile
from dataclasses import dataclass, replace
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Tuple

from dashboard import calc
from dashboard.prices import TAIPEI_TZ

RECORDS_FILE = Path("generated") / "daily_records.json"


@dataclass(frozen=True)
class DailyRecord:
    day: date
    recorded_at: datetime
    pnl_twd: float
    pnl_ratio: Optional[float]
    total_assets_twd: float
    net_worth_twd: float
    debt_twd: float
    cost_twd: float
    usd_twd: float
    weights: Dict[str, Optional[float]]


Records = Dict[date, DailyRecord]


def sorted_records(records: Mapping[date, DailyRecord]) -> List[DailyRecord]:
    return sorted(records.values(), key=lambda record: record.day)


def records_path(clone: Path) -> Optional[Path]:
    """Where this clone records, or None for a worktree (or anything that is not the main clone)."""
    return clone / RECORDS_FILE if (clone / ".git").is_dir() else None


def record_from(dashboard: calc.Dashboard, computed_at: datetime) -> DailyRecord:
    return DailyRecord(
        day=computed_at.astimezone(TAIPEI_TZ).date(),
        recorded_at=computed_at,
        pnl_twd=dashboard.pnl,
        pnl_ratio=dashboard.pnl_ratio,
        total_assets_twd=dashboard.total_assets,
        net_worth_twd=dashboard.net_worth,
        debt_twd=dashboard.debt,
        cost_twd=dashboard.cost,
        usd_twd=dashboard.usd_twd,
        weights={key: dashboard.categories[key].weight for key in calc.CATEGORIES},
    )


def upsert(records: Mapping[date, DailyRecord], record: DailyRecord) -> Records:
    """The records with ``record`` as its day's entry. Equal to ``records`` when only the time differs."""
    stored = records.get(record.day)
    if stored is not None and replace(record, recorded_at=stored.recorded_at) == stored:
        return dict(records)
    return {**records, record.day: record}


def to_json(records: Mapping[date, DailyRecord]) -> str:
    rows = [
        {
            "date": record.day.isoformat(),
            "recorded_at": record.recorded_at.isoformat(timespec="seconds"),
            "pnl_twd": record.pnl_twd,
            "pnl_ratio": record.pnl_ratio,
            "total_assets_twd": record.total_assets_twd,
            "net_worth_twd": record.net_worth_twd,
            "debt_twd": record.debt_twd,
            "cost_twd": record.cost_twd,
            "usd_twd": record.usd_twd,
            "weights": dict(record.weights),
        }
        for record in sorted_records(records)
    ]
    return json.dumps(rows, ensure_ascii=False, allow_nan=False, indent=1) + "\n"


def _number(row: Mapping[str, Any], key: str, optional: bool = False) -> Optional[float]:
    value = row[key]
    if value is None and optional:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} 不是數字：{value!r}")
    return float(value)


def from_json(text: str) -> Records:
    """Parse the file. Raises ValueError on anything that is not the shape ``to_json`` writes."""
    rows = json.loads(text)
    if not isinstance(rows, list):
        raise ValueError("最外層不是清單")
    records: Records = {}
    for row in rows:
        try:
            weights = row["weights"]
            if not isinstance(weights, dict) or set(weights) != set(calc.CATEGORIES):
                raise ValueError(f"weights 的類別不對：{weights!r}")
            record = DailyRecord(
                day=date.fromisoformat(row["date"]),
                recorded_at=datetime.fromisoformat(row["recorded_at"]),
                pnl_twd=_number(row, "pnl_twd"),
                pnl_ratio=_number(row, "pnl_ratio", optional=True),
                total_assets_twd=_number(row, "total_assets_twd"),
                net_worth_twd=_number(row, "net_worth_twd"),
                debt_twd=_number(row, "debt_twd"),
                cost_twd=_number(row, "cost_twd"),
                usd_twd=_number(row, "usd_twd"),
                weights={key: _number(weights, key, optional=True) for key in calc.CATEGORIES},
            )
        except (KeyError, TypeError) as error:
            raise ValueError(f"紀錄格式不對：{row!r}") from error
        records[record.day] = record
    return records


def load(path: Path) -> Tuple[Records, Optional[str]]:
    """The records in the file and a problem to report. A missing file is no records and no problem."""
    try:
        return from_json(path.read_text(encoding="utf-8")), None
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as error:
        return {}, f"{type(error).__name__}: {error}"


def save(path: Path, records: Mapping[date, DailyRecord]) -> None:
    """Replace the file in one step, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False)
    try:
        with handle:
            handle.write(to_json(records))
        os.replace(handle.name, path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise
