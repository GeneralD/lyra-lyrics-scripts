#!/usr/bin/env python3
"""Multi-source lyrics fallback dispatcher for lyra.

Launches every source script under sources/ concurrently, collects every
source that succeeds before one shared wall-clock deadline, and prints one
line of JSON, {"results": [...]}, with one entry per successful source in
SOURCES priority order (best first), each carrying a human-readable "label".
lyra shows them as candidates in its picker and resolves automatically with
the first entry that passes its own match validator. Because all sources race
the same SOURCE_TIMEOUT budget (measured from launch, not per-source), the
sources never run one after another.

A source counts as a match only when it exits zero and prints one JSON
object with a track_name and plain_lyrics or synced_lyrics; a non-zero exit,
a timeout, output that is not UTF-8 or not such an object is "no match", the
same as a failure. When no source matches, this script exits non-zero with
no output. Every source speaks the same contract — title and artist as the
last two argv, one LRCLib-shaped JSON object on stdout, non-zero exit means
"no match" — so any source can also be wired directly as [lyrics]
fallback_command, and a new source is added by dropping a script into
sources/ and listing it in SOURCES and LABELS.

Trade-off: the run lasts until every source has answered or the deadline
passes, instead of ending at the first success, so one hung source costs up
to SOURCE_TIMEOUT (12 s) on every lookup. In return, lyra gets every
candidate to offer. The deadline is still the hard cap and all sources are
killed when it passes (or once all have answered).

Priority: j-lyric.net first (Japanese catalog, canonical naming), uta-net
second (largest Japanese catalog; exact title+artist match, so a hit is
high-confidence), JOYSOUND third (karaoke catalog with licensed lyrics;
exact title, artist exact or contained), KuGou last (broad catalog,
LRC-derived). utamap.com was a planned source but
its lyric servers stopped responding entirely (TCP timeout on both 80 and
443 as of 2026-07, while the news/bbs subdomains stay up); add
sources/utamap.py and list it here if the site ever returns.

Keep [lyrics] timeout_ms comfortably above SOURCE_TIMEOUT — lyra's timeout
covers this whole dispatcher run, and with every source awaited a hung one
now makes the run last the full SOURCE_TIMEOUT (a timeout_ms of 15000
against 12 s still fits). SOURCE_TIMEOUT is deliberately most of
that budget so a slow-but-successful source (each needs 2-3 sequential
HTTP calls) is not killed early. The matching invariant on the source
side: each source's worst case (request count x its per-request timeout)
must fit within SOURCE_TIMEOUT, or its slowest valid hit gets killed.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

SOURCES = ["jlyric.py", "utanet.py", "joysound.py", "kugou.py"]
LABELS = {
    "jlyric.py": "j-lyric.net",
    "utanet.py": "uta-net",
    "joysound.py": "JOYSOUND",
    "kugou.py": "KuGou",
}
SOURCE_TIMEOUT = 12


def spawned(source, title, artist):
    script = Path(__file__).resolve().parent / "sources" / source
    return subprocess.Popen(
        [sys.executable, str(script), title, artist],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
    )


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def resolved(proc, deadline, label):
    """The source's entry, or None when it timed out or gave no usable match."""
    try:
        out, _ = proc.communicate(timeout=max(0.1, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        proc.kill()
        return None
    except UnicodeDecodeError:
        # Output that is not UTF-8 is no match, like a non-zero exit.
        return None
    if proc.returncode != 0:
        return None
    try:
        entry = json.loads(out)
    except (ValueError, RecursionError):
        # Not JSON (or nested too deep to parse) is no match.
        return None
    if not isinstance(entry, dict) or not has_text(entry.get("track_name")):
        return None
    if not (has_text(entry.get("plain_lyrics")) or has_text(entry.get("synced_lyrics"))):
        return None
    return {**entry, "label": label}


def main():
    # UTF-8 out whatever the locale: a source may answer in raw UTF-8.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if len(sys.argv) < 3:
        sys.exit(1)
    title, artist = sys.argv[-2], sys.argv[-1]

    deadline = time.monotonic() + SOURCE_TIMEOUT
    procs = [spawned(source, title, artist) for source in SOURCES]
    # Collected in SOURCES order, each waiting only for what is left of the
    # shared deadline, so a slow early source never extends the others' time.
    entries = [resolved(proc, deadline, LABELS[source]) for source, proc in zip(SOURCES, procs)]
    for proc in procs:
        if proc.poll() is None:
            proc.kill()

    results = [entry for entry in entries if entry]
    if not results:
        sys.exit(1)
    print(json.dumps({"results": results}, ensure_ascii=False))


if __name__ == "__main__":
    main()
