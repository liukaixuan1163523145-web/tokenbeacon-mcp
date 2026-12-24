"""Offline tests. No API requests or credentials required."""

import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import tokenbeacon_cli as cli
import tokenbeacon_core as core

NOW = 1800000000


def fixture():
    return {
        "now": NOW,
        "sites": {
            "a": {
                "name": "A",
                "gateway": [
                    [NOW - 5, 1, 50, 401, "extra"],
                    [NOW - 20, 0, 6500, 0],
                    [NOW - 12, 1, 20, 200],
                ],
                "invite": "drop",
            },
            "b": {
                "name": "B",
                "gateway": [[NOW - 5, 1, 90, 401], [NOW - 10, 1, 100, 401]],
            },
            "c": {"name": "C", "gateway": [[NOW - 1300, 1, 5, 200]]},
            "d": {"name": "D", "gateway": []},
            "e": {"name": "E", "gateway": [[NOW - 50, 0, 10, 429]]},
        },
    }


class Tests(unittest.TestCase):
    def test_quantiles(self):
        self.assertEqual(core.percentile(list(range(1, 101)), 95), 95)
        self.assertIsNone(core.percentile([], 50))

    def test_denominator(self):
        data = core.snapshot(fixture())
        row = core.rank(data, min_samples=2, sort="p95")["items"][0]
        self.assertEqual(
            (row["id"], row["uptime_pct"], row["p50_ms"], row["p95_ms"]),
            ("a", 66.667, 20, 50),
        )
        self.assertEqual(core.rank(data, min_samples=2)["items"][0]["id"], "b")

    def test_exclusions(self):
        r = core.rank(core.snapshot(fixture()))
        self.assertFalse(r["items"])
        self.assertEqual(
            [i["reason"] for i in r["excluded"]],
            ["有效样本不足", "有效样本不足", "样本过期", "无样本", "最近限流"],
        )

    def test_window_and_duplicates(self):
        f = fixture()
        f["sites"]["a"]["gateway"] += [
            [NOW - 86400, 1, 1, 200],
            [NOW + 1, 1, 2, 200],
            [NOW - 5, 1, 50, 401],
        ]
        data = core.snapshot(f)
        self.assertEqual(len(data["sites"]["a"]["gateway"]), 3)
        self.assertNotIn("extra", str(data))
        self.assertNotIn("invite", str(data))
        self.assertEqual(core.snapshot(data), data)

    def test_bad_sources(self):
        for f in [
            [],
            {},
            dict(fixture(), fallback=True),
            dict(
                fixture(), sites={"x": {"name": "x", "gateway": [[NOW, 1, -10, 200]]}}
            ),
        ]:
            with self.assertRaises(core.DataError):
                core.snapshot(f)
        with (
            patch.object(core, "request_json", return_value=fixture()),
            patch.object(core.time, "time", return_value=NOW + 1300),
            self.assertRaises(core.DataError),
        ):
            core.snapshot()

    def test_bad_query(self):
        with (
            patch.object(
                core,
                "request_json",
                return_value={"id": 1, "jsonrpc": "2.0", "result": {"isError": True}},
            ),
            self.assertRaises(core.DataError),
        ):
            core.call("gateway_status")

    def test_shortlist(self):
        f = fixture()
        f["sites"]["b"]["gateway"] = [[NOW - i, 1, 20, 401] for i in range(30)]
        q = {
            "items": [
                {"station": "a", "totalCny": 1},
                {"station": "b", "totalCny": 2},
                {"station": "unknown", "totalCny": 0},
            ]
        }
        with (
            patch.object(core, "call", return_value=q),
            patch.object(core, "snapshot", return_value=core.snapshot(f)),
        ):
            r = core.shortlist("test", 100, 10, 20)
        self.assertEqual([x["station"] for x in r["items"]], ["b"])

    def test_replay(self):
        with (
            TemporaryDirectory() as tmp,
            patch.object(core, "request_json", return_value=fixture()) as network,
            patch.object(core.time, "time", return_value=NOW),
        ):
            path = str(Path(tmp) / "sample.json")
            outputs = []
            for flag in ["--save", "--from-file"]:
                with (
                    patch(
                        "sys.argv",
                        ["tokenbeacon", "rank", flag, path, "--min-samples", "2"],
                    ),
                    redirect_stdout(StringIO()) as out,
                ):
                    cli.main()
                    outputs.append(out.getvalue())
            self.assertEqual(network.call_count, 1)
            self.assertEqual(outputs[0], outputs[1])
            self.assertIn("66.67%", outputs[0])
            self.assertIn("sites", json.loads(Path(path).read_text(encoding="utf8")))

    def test_markdown(self):
        f = fixture()
        f["sites"]["b"]["name"] = "<script>|[x](x)"
        text = cli.markdown(core.rank(core.snapshot(f), min_samples=1))
        self.assertNotIn("<script>", text)
        self.assertNotIn("[x](x)", text)


if __name__ == "__main__":
    unittest.main()
