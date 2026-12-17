"""Hermetic tests for the lyrics fallback dispatcher.

The dispatcher is copied next to a temp sources/ directory of stub scripts, so
it resolves the stubs the way it resolves the real sources and no website is
ever called. Each stub prints a canned stdout and exits with a canned code.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

DISPATCHER = Path(__file__).resolve().parent.parent / "lyrics-fallback.py"
NAMES = ["jlyric.py", "utanet.py", "joysound.py", "kugou.py"]


def entry(title, **extra):
    return {"track_name": title, "artist_name": "A", "plain_lyrics": f"lyrics of {title}", **extra}


def ok(payload):
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"stdout": text, "code": 0}


FAIL = {"stdout": "", "code": 1}


class Dispatcher(unittest.TestCase):
    def run_with(self, stubs, args=("Title", "Artist")):
        """stubs maps source file name -> {"stdout", "code", optional "sleep"}."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sources").mkdir()
            (root / "lyrics-fallback.py").write_text(DISPATCHER.read_text(encoding="utf-8"), encoding="utf-8")
            for name in NAMES:
                stub = stubs.get(name, FAIL)
                (root / "sources" / name).write_text(
                    "import sys, time\n"
                    f"time.sleep({stub.get('sleep', 0)})\n"
                    f"sys.stdout.buffer.write({stub['stdout'].encode('utf-8')!r})\n"
                    f"sys.exit({stub['code']})\n",
                    encoding="utf-8",
                )
            return subprocess.run(
                [sys.executable, str(root / "lyrics-fallback.py"), *args],
                capture_output=True, text=True, encoding="utf-8", timeout=30,
            )

    def results_of(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout.count("\n"), 1, "one line of JSON")
        return json.loads(proc.stdout)["results"]

    def test_two_successes_give_two_entries_in_priority_order_with_labels(self):
        proc = self.run_with({"utanet.py": ok(entry("U")), "kugou.py": ok(entry("K", synced_lyrics="[00:01.00] k"))})
        results = self.results_of(proc)
        self.assertEqual([r["label"] for r in results], ["uta-net", "KuGou"])
        self.assertEqual([r["track_name"] for r in results], ["U", "K"])
        self.assertEqual(results[1]["synced_lyrics"], "[00:01.00] k")

    def test_priority_order_holds_when_a_later_source_answers_first(self):
        proc = self.run_with({"jlyric.py": {**ok(entry("J")), "sleep": 1}, "kugou.py": ok(entry("K"))})
        self.assertEqual([r["label"] for r in self.results_of(proc)], ["j-lyric.net", "KuGou"])

    def test_one_success_is_still_wrapped_in_results(self):
        proc = self.run_with({"joysound.py": ok(entry("Jo"))})
        results = self.results_of(proc)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["label"], "JOYSOUND")

    def test_all_four_sources_get_their_labels(self):
        proc = self.run_with({n: ok(entry(n)) for n in NAMES})
        self.assertEqual([r["label"] for r in self.results_of(proc)], ["j-lyric.net", "uta-net", "JOYSOUND", "KuGou"])

    def test_japanese_text_survives(self):
        proc = self.run_with({"jlyric.py": ok(entry("夜に駆ける"))})
        self.assertEqual(self.results_of(proc)[0]["plain_lyrics"], "lyrics of 夜に駆ける")

    def test_malformed_outputs_are_skipped_not_fatal(self):
        bad = {
            "jlyric.py": ok("not json at all"),
            "utanet.py": ok(["a", "list"]),
            "joysound.py": ok({"artist_name": "A", "plain_lyrics": "no title"}),
            "kugou.py": ok(entry("K")),
        }
        proc = self.run_with(bad)
        self.assertEqual([r["label"] for r in self.results_of(proc)], ["KuGou"])
        self.assertNotIn("Traceback", proc.stderr)

    def test_entry_without_lyrics_or_with_non_string_fields_is_skipped(self):
        stubs = {
            "jlyric.py": ok({"track_name": "T"}),
            "utanet.py": ok({"track_name": "T", "plain_lyrics": "  "}),
            "joysound.py": ok({"track_name": 5, "plain_lyrics": "x"}),
            "kugou.py": ok({"track_name": "T", "synced_lyrics": "[00:01.00] x"}),
        }
        self.assertEqual([r["label"] for r in self.results_of(self.run_with(stubs))], ["KuGou"])

    def test_deeply_nested_json_is_no_match_without_traceback(self):
        proc = self.run_with({"jlyric.py": ok("[" * 100000), "kugou.py": ok(entry("K"))})
        self.assertEqual([r["label"] for r in self.results_of(proc)], ["KuGou"])
        self.assertNotIn("Traceback", proc.stderr)

    def test_non_zero_exit_with_valid_json_is_no_match(self):
        proc = self.run_with({"jlyric.py": {"stdout": json.dumps(entry("J")), "code": 2}, "kugou.py": ok(entry("K"))})
        self.assertEqual([r["label"] for r in self.results_of(proc)], ["KuGou"])

    def test_non_utf8_output_is_no_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sources").mkdir()
            (root / "lyrics-fallback.py").write_text(DISPATCHER.read_text(encoding="utf-8"), encoding="utf-8")
            for name in NAMES:
                body = "import sys\nsys.stdout.buffer.write(b'\\xff\\xfe')\n" if name == "jlyric.py" else "import sys\nsys.exit(1)\n"
                (root / "sources" / name).write_text(body, encoding="utf-8")
            proc = subprocess.run([sys.executable, str(root / "lyrics-fallback.py"), "T", "A"], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))

    def test_all_fail_exits_non_zero_with_no_output(self):
        proc = self.run_with({})
        self.assertEqual((proc.returncode, proc.stdout), (1, ""))

    def test_all_malformed_exits_non_zero_with_no_output(self):
        proc = self.run_with({n: ok("garbage") for n in NAMES})
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr), (1, "", ""))

    def test_missing_arguments_exit_non_zero(self):
        self.assertEqual(self.run_with({}, args=("OnlyTitle",)).returncode, 1)

    def test_sources_run_concurrently_not_sequentially(self):
        import time
        stubs = {n: {**ok(entry(n)), "sleep": 1.5} for n in NAMES}
        start = time.monotonic()
        proc = self.run_with(stubs)
        elapsed = time.monotonic() - start
        self.assertEqual(len(self.results_of(proc)), 4)
        self.assertLess(elapsed, 4.5, "four 1.5 s sources must overlap, not add up to 6 s")


if __name__ == "__main__":
    unittest.main()
