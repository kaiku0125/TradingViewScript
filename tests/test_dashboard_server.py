import json
import os
import re
import shutil
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

from dashboard import calc, server, snapshot, source
from dashboard.prices import TAIPEI_TZ, PriceFeed
from tests.test_dashboard_snapshot import set_constant


REPO_ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 1, 10, 49, tzinfo=TAIPEI_TZ)
# URL fragment -> price. Every source reads its own field out of the same response.
PRICES = {
    "BTC-USD": 60000.0,
    "ETH-USD": 1700.0,
    "ADAUSDT": 0.5,
    "BNBUSDT": 500.0,
    "CRO-USD": 0.1,
    "chart/MSTR": 300.0,
    "tse_0050": 150.0,
    "TWD=X": 32.0,
}
CALC_PRICES = {"BTC": 60000.0, "ETH": 1700.0, "ADA": 0.5, "BNB": 500.0, "CRO": 0.1, "MSTR": 300.0, "0050": 150.0, "USD/TWD": 32.0}


class FakeNetwork:
    def __init__(self) -> None:
        self.down = False

    def fetch(self, url: str):
        if self.down:
            raise URLError("down")
        price = next(value for fragment, value in PRICES.items() if fragment in url)
        return {
            "data": {"amount": price},
            "price": price,
            "chart": {"result": [{"meta": {"regularMarketPrice": price}}]},
            "msgArray": [{"z": price}],
            "rates": {"TWD": price},
        }


class ServerTest(unittest.TestCase):
    def setUp(self) -> None:
        workdir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, workdir)
        self.workdir = workdir
        self.source_path = workdir / "PNLRebalance"
        shutil.copy(REPO_ROOT / "PNLRebalance", self.source_path)
        self.network = FakeNetwork()
        self.service = server.Service(self.source_path, PriceFeed(fetch=self.network.fetch, now=lambda: NOW), now=lambda: NOW)
        httpd = server.make_server(self.service, 0)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        self.base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def get(self, path: str):
        with urlopen(self.base + path, timeout=5) as response:
            return response.status, response.headers["Content-Type"], response.read()

    def snapshot(self) -> dict:
        status, content_type, body = self.get("/api/snapshot")
        self.assertEqual((status, content_type), (200, "application/json; charset=utf-8"))
        return json.loads(body)

    def rewrite_source(self, content: str) -> None:
        stat = self.source_path.stat()
        self.source_path.write_text(content, encoding="utf-8")
        # Same-size rewrites within one clock tick can keep the old mtime; move it explicitly.
        os.utime(self.source_path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    def expected_dashboard(self, content: str) -> dict:
        portfolio = snapshot.portfolio_from_source(source.parse_source(content))
        return json.loads(json.dumps(snapshot.jsonable(calc.compute(portfolio, CALC_PRICES))))

    def test_snapshot_carries_the_tape_side_column_and_todo(self) -> None:
        self.service.refresh()

        body = self.snapshot()

        content = self.source_path.read_text(encoding="utf-8")
        history = source.parse_source(content).history
        self.assertEqual(body["state"], "fresh")
        self.assertEqual(body["errors"], [])
        self.assertEqual(body["updated_at"], "2026-12-01T10:49:00+08:00")
        self.assertEqual({key: quote["value"] for key, quote in body["quotes"].items()}, CALC_PRICES)
        self.assertTrue(all(quote["status"] == "fresh" for quote in body["quotes"].values()))
        self.assertEqual(body["dashboard"], self.expected_dashboard(content))
        for field in ("total_assets", "net_worth", "pnl", "pnl_ratio", "cash", "investments", "cost",
                      "holding_pnl_total", "realized_total", "pnl_unrecorded", "debt", "debt_ratio", "todo_categories", "todo_assets"):
            self.assertIn(field, body["dashboard"])
        self.assertEqual(body["last_record"]["date"], history[-1].day.isoformat())
        self.assertEqual(body["pnl_change"], body["dashboard"]["pnl"] - history[-1].pnl_twd)

    def test_history_carries_every_record_and_its_extremes(self) -> None:
        self.service.refresh()

        body = self.snapshot()

        content = self.source_path.read_text(encoding="utf-8")
        lines = re.findall(r"array\.push\(rdArray, newData\((\d+), (\d+), (\d+), (-?[\d.]+)\)\)", content)
        records = [(f"{int(y):04d}-{int(m):02d}-{int(d):02d}", float(v)) for y, m, d, v in lines]
        self.assertGreater(len(records), 100)
        self.assertEqual(len(body["history"]), content.count("array.push(rdArray"))
        self.assertEqual([(r["date"], r["pnl_twd"]) for r in body["history"]], records)
        high = max(records, key=lambda record: record[1])
        low = min(records, key=lambda record: record[1])
        self.assertEqual(body["history_high"], {"date": high[0], "pnl_twd": high[1]})
        self.assertEqual(body["history_low"], {"date": low[0], "pnl_twd": low[1]})

    def test_extremes_follow_the_file(self) -> None:
        content = self.source_path.read_text(encoding="utf-8")
        marker = "array.push(rdArray, newData(2022, 6, 1, 7161))"
        self.assertIn(marker, content)
        self.rewrite_source(content.replace(marker, "array.push(rdArray, newData(2022, 6, 1, 99999999))")
                            .replace("array.push(rdArray, newData(2022, 6, 6, -5161))",
                                     "array.push(rdArray, newData(2022, 6, 6, -99999999))"))
        self.service.refresh()

        body = self.snapshot()

        self.assertEqual(body["history_high"], {"date": "2022-06-01", "pnl_twd": 99999999})
        self.assertEqual(body["history_low"], {"date": "2022-06-06", "pnl_twd": -99999999})

    def test_detail_rows_arrive_in_display_order(self) -> None:
        self.service.refresh()

        d = self.snapshot()["dashboard"]

        self.assertEqual(list(d["categories"]), ["cash", "tw", "us", "crypto"])
        self.assertEqual(list(d["assets"]), ["0050", "MSTR", "BTC", "ETH", "ADA", "BNB", "CRO"])
        self.assertEqual([d["assets"][symbol]["category"] for symbol in d["assets"]],
                         ["tw", "us", "crypto", "crypto", "crypto", "crypto", "crypto"])
        self.assertEqual(sorted(d["categories_by_deviation"]), sorted(d["categories"]))
        self.assertEqual(sorted(d["assets_by_severity"]), sorted(d["assets"]))
        for row in list(d["categories"].values()) + list(d["assets"].values()):
            self.assertIn(row["status"], ("over", "watch", "ok"))
            self.assertLessEqual(row["band_low"], row["target"])
            self.assertGreaterEqual(row["band_high"], row["target"])

    def test_changed_file_is_read_on_the_next_round(self) -> None:
        self.service.refresh()
        before = self.snapshot()["dashboard"]["cash"]

        content = self.source_path.read_text(encoding="utf-8")
        bank1 = source.parse_source(content).bank_twd["BANK1_AVAL"]
        self.rewrite_source(set_constant(content, "BANK1_AVAL", repr(bank1 + 1000.0)))
        self.service.refresh()

        self.assertEqual(self.snapshot()["dashboard"]["cash"], before + 1000.0)

    def test_broken_file_reports_an_error_and_keeps_the_old_data(self) -> None:
        self.service.refresh()
        before = self.snapshot()["dashboard"]

        content = self.source_path.read_text(encoding="utf-8")
        self.rewrite_source(content.replace("// === AUTO-GENERATED USD START ===", ""))
        self.service.refresh()
        body = self.snapshot()

        self.assertEqual(body["dashboard"], before)
        self.assertEqual(len(body["errors"]), 1)
        self.assertTrue(body["errors"][0].startswith("PNLRebalance 讀取失敗："), body["errors"])

        self.rewrite_source(content)
        self.service.refresh()
        self.assertEqual(self.snapshot()["errors"], [])

    def test_no_quotes_yet_is_not_ready(self) -> None:
        self.assertEqual(self.snapshot()["state"], "not_ready")

        self.network.down = True
        self.service.refresh()
        body = self.snapshot()

        self.assertEqual(body["state"], "not_ready")
        self.assertIsNone(body["dashboard"])
        self.assertTrue(body["errors"][0].startswith("報價尚未就緒："), body["errors"])
        self.assertTrue(all(quote["status"] == "missing" for quote in body["quotes"].values()))

    def test_failed_quote_round_keeps_the_last_values_as_stale(self) -> None:
        self.service.refresh()
        self.network.down = True
        self.service.refresh()

        body = self.snapshot()

        self.assertEqual(body["state"], "fresh")
        self.assertEqual(body["quotes"]["BTC"]["status"], "stale")
        self.assertEqual(body["quotes"]["BTC"]["value"], 60000.0)
        self.assertIn("down", body["quotes"]["BTC"]["error"])

    def recording_service(self) -> server.Service:
        feed = PriceFeed(fetch=self.network.fetch, now=lambda: NOW)
        return server.Service(self.source_path, feed, now=lambda: NOW, records_path=self.records_path)

    @property
    def records_path(self) -> Path:
        return self.workdir / "generated" / "daily_records.json"

    def test_a_fresh_round_records_today(self) -> None:
        service = self.recording_service()

        service.refresh()

        body = json.loads(service.snapshot_body())
        rows = json.loads(self.records_path.read_text(encoding="utf-8"))
        self.assertEqual([row["date"] for row in rows], ["2026-12-01"])
        self.assertEqual(rows[0]["pnl_twd"], body["dashboard"]["pnl"])
        self.assertEqual(rows[0]["net_worth_twd"], body["dashboard"]["net_worth"])
        self.assertEqual(body["daily"], [{
            "date": "2026-12-01",
            "pnl_twd": body["dashboard"]["pnl"],
            "total_assets_twd": body["dashboard"]["total_assets"],
            "net_worth_twd": body["dashboard"]["net_worth"],
            "debt_twd": body["dashboard"]["debt"],
            "weights": {key: row["weight"] for key, row in body["dashboard"]["categories"].items()},
        }])

    def test_a_later_round_with_new_prices_replaces_the_day(self) -> None:
        service = self.recording_service()
        service.refresh()
        first = json.loads(self.records_path.read_text(encoding="utf-8"))[0]["pnl_twd"]

        self.addCleanup(PRICES.__setitem__, "BTC-USD", PRICES["BTC-USD"])
        PRICES["BTC-USD"] += 1000.0
        service.refresh()

        rows = json.loads(self.records_path.read_text(encoding="utf-8"))
        self.assertEqual(len(rows), 1)
        self.assertNotEqual(rows[0]["pnl_twd"], first)
        self.assertEqual(rows[0]["pnl_twd"], json.loads(service.snapshot_body())["dashboard"]["pnl"])

    def test_a_round_with_the_same_values_does_not_rewrite(self) -> None:
        service = self.recording_service()
        service.refresh()
        self.records_path.unlink()

        service.refresh()

        self.assertFalse(self.records_path.exists())

    def test_a_round_without_quotes_does_not_write(self) -> None:
        self.network.down = True
        service = self.recording_service()

        service.refresh()

        self.assertFalse(self.records_path.exists())

    def test_without_a_records_path_nothing_is_written(self) -> None:
        self.service.refresh()

        self.assertEqual(self.snapshot()["daily"], [])
        self.assertEqual([path.name for path in self.workdir.iterdir()], ["PNLRebalance"])

    def test_an_unreadable_file_is_reported_and_left_alone(self) -> None:
        self.records_path.parent.mkdir()
        self.records_path.write_text("[{broken", encoding="utf-8")
        service = self.recording_service()

        service.refresh()

        body = json.loads(service.snapshot_body())
        self.assertEqual(self.records_path.read_text(encoding="utf-8"), "[{broken")
        self.assertEqual(body["state"], "fresh")
        self.assertEqual(body["daily"], [])
        self.assertEqual(len(body["errors"]), 1)
        self.assertTrue(body["errors"][0].startswith("每日紀錄讀取失敗"), body["errors"])

    def test_records_survive_a_restart(self) -> None:
        self.recording_service().refresh()

        restarted = self.recording_service()

        self.assertEqual([row["date"] for row in json.loads(restarted.snapshot_body())["daily"]], ["2026-12-01"])

    def test_serves_the_page_and_its_files(self) -> None:
        for path, content_type in (
            ("/", "text/html; charset=utf-8"),
            ("/app.js", "text/javascript; charset=utf-8"),
            ("/lightweight-charts.js", "text/javascript; charset=utf-8"),
            ("/style.css", "text/css; charset=utf-8"),
        ):
            with self.subTest(path=path):
                status, served_type, body = self.get(path)
                self.assertEqual((status, served_type), (200, content_type))
                self.assertTrue(body)


if __name__ == "__main__":
    unittest.main()
