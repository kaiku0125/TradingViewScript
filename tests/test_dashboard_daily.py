import json
import shutil
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dashboard import calc, daily, snapshot, source
from tests.test_dashboard_snapshot import NOW, PNL_CONTENT, fresh_quotes


def record(day: date, pnl: float, at: datetime = NOW) -> daily.DailyRecord:
    return daily.DailyRecord(
        day=day,
        recorded_at=at,
        pnl_twd=pnl,
        pnl_ratio=None if pnl == 0 else pnl / 1_000_000,
        total_assets_twd=5_000_000.5,
        net_worth_twd=4_100_000.25,
        debt_twd=-900_000.0,
        cost_twd=4_000_000.0,
        usd_twd=32.846,
        weights={"cash": 0.2, "tw": 0.04, "us": None, "crypto": 0.71},
    )


class DailyRecordsTest(unittest.TestCase):
    def setUp(self) -> None:
        workdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, workdir)
        self.workdir = workdir
        self.path = workdir / "generated" / "daily_records.json"

    def test_saved_records_load_back_unchanged(self) -> None:
        records = {day: record(day, pnl) for day, pnl in ((date(2026, 12, 2), -12.5), (date(2026, 12, 1), 0.0))}

        daily.save(self.path, records)

        self.assertEqual(daily.load(self.path), (records, None))

    def test_file_lists_one_object_per_day_in_date_order(self) -> None:
        records = daily.upsert(daily.upsert({}, record(date(2026, 12, 3), 3.0)), record(date(2026, 12, 1), 1.0))

        daily.save(self.path, records)

        rows = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual([row["date"] for row in rows], ["2026-12-01", "2026-12-03"])
        self.assertEqual(rows[0]["recorded_at"], "2026-12-01T10:49:05+08:00")
        self.assertEqual(rows[0]["weights"], {"cash": 0.2, "tw": 0.04, "us": None, "crypto": 0.71})

    def test_same_day_replaces_and_a_new_day_appends(self) -> None:
        first = daily.upsert({}, record(date(2026, 12, 1), 1.0))
        replaced = daily.upsert(first, record(date(2026, 12, 1), 2.0, NOW + timedelta(hours=1)))
        appended = daily.upsert(replaced, record(date(2026, 12, 2), 3.0))

        self.assertEqual([(r.day, r.pnl_twd) for r in daily.sorted_records(replaced)], [(date(2026, 12, 1), 2.0)])
        self.assertEqual([(r.day, r.pnl_twd) for r in daily.sorted_records(appended)],
                         [(date(2026, 12, 1), 2.0), (date(2026, 12, 2), 3.0)])

    def test_same_values_later_keep_the_stored_record(self) -> None:
        stored = daily.upsert({}, record(date(2026, 12, 1), 1.0))

        again = daily.upsert(stored, record(date(2026, 12, 1), 1.0, NOW + timedelta(minutes=5)))

        self.assertEqual(again, stored)
        self.assertEqual(again[date(2026, 12, 1)].recorded_at, NOW)

    def test_missing_file_is_no_records_and_no_problem(self) -> None:
        self.assertEqual(daily.load(self.path), ({}, None))

    def test_unreadable_file_is_reported(self) -> None:
        self.path.parent.mkdir()
        for content in ("{not json", '{"date": "2026-12-01"}', '[{"date": "2026-12-01"}]'):
            with self.subTest(content=content):
                self.path.write_text(content, encoding="utf-8")

                records, problem = daily.load(self.path)

                self.assertEqual(records, {})
                self.assertIsNotNone(problem)

    def test_the_day_is_the_taipei_date(self) -> None:
        dashboard = snapshot.evaluate(source.parse_source(PNL_CONTENT), fresh_quotes(), NOW).dashboard
        # 16:30 UTC on 1 December is already 2 December in Taipei.
        at = datetime(2026, 12, 1, 16, 30, tzinfo=timezone.utc)

        made = daily.record_from(dashboard, at)

        self.assertEqual(made.day, date(2026, 12, 2))
        self.assertEqual((made.pnl_twd, made.total_assets_twd, made.net_worth_twd, made.debt_twd),
                         (dashboard.pnl, dashboard.total_assets, dashboard.net_worth, dashboard.debt))
        self.assertEqual(made.weights, {key: dashboard.categories[key].weight for key in calc.CATEGORIES})

    def test_only_the_main_clone_records(self) -> None:
        main = self.workdir / "main"
        (main / ".git").mkdir(parents=True)
        worktree = self.workdir / "worktree"
        worktree.mkdir()
        (worktree / ".git").write_text("gitdir: /somewhere/.git/worktrees/x\n", encoding="utf-8")

        self.assertEqual(daily.records_path(main), main / "generated" / "daily_records.json")
        self.assertIsNone(daily.records_path(worktree))
        self.assertIsNone(daily.records_path(self.workdir / "nothing"))


if __name__ == "__main__":
    unittest.main()
