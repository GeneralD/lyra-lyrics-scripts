#!/usr/bin/env python3
"""KuGou lyrics source for lyra.

Called with the track title and artist as the last two arguments; prints
LRCLib-shaped JSON ({track_name, artist_name, plain_lyrics}) on success and
exits 1 when no lyrics are found.

KuGou's keyless lyric API is a three-step flow: search the song hash, list
lyric candidates for that hash, then download the picked candidate as LRC,
strip the timestamps, and wash out KuGou's non-lyric header lines.
"""
import base64
import json
import re
import sys
import urllib.parse
import urllib.request

SEARCH_URL = "http://mobilecdn.kugou.com/api/v3/search/song?keyword={}&page=1&pagesize=5"
CANDIDATES_URL = "http://krcs.kugou.com/search?ver=1&man=yes&client=mobi&hash={}"
DOWNLOAD_URL = "http://lyrics.kugou.com/download?ver=1&client=pc&id={}&accesskey={}&fmt=lrc&charset=utf8"
# A hit needs 3 sequential requests (search, candidates, download); keep
# 3 x TIMEOUT within the dispatcher's SOURCE_TIMEOUT (12 s) so a slow but
# succeeding run finishes before the shared deadline kills it.
TIMEOUT = 4

CREDIT_PATTERN = re.compile(
    r"^\s*[（(【\[]?\s*(作?[词詞]|作?曲|[编編]曲|歌手?|演唱|翻[译譯]|监制|製作|制作|提供|出品|[发發]行)\s*[:：]"
)
PROMO_PATTERN = re.compile(r"https?://|www\.|酷狗|QQ音乐", re.IGNORECASE)
HEADER_SCAN_LINES = 6


def fetched_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        charset = response.headers.get_content_charset() or "utf-8"
        return json.loads(response.read().decode(charset, errors="replace"))


def normalized(text):
    return re.sub(r"\s+", "", text).casefold()


def matched_hash(title, artist):
    query = urllib.parse.quote(f"{title} {artist}")
    songs = fetched_json(SEARCH_URL.format(query)).get("data", {}).get("info", [])
    titled = [s for s in songs if normalized(title) in normalized(s.get("songname", ""))]
    # KuGou may list artists in simplified Chinese, so an artist match is
    # preferred but not required once the title matches.
    by_artist = [s for s in titled if normalized(artist) in normalized(s.get("singername", ""))]
    return next(iter(by_artist or titled), {}).get("hash")


def plain_lyrics(song_hash):
    candidates = fetched_json(CANDIDATES_URL.format(song_hash)).get("candidates", [])
    if not candidates:
        return None
    picked = candidates[0]
    payload = fetched_json(DOWNLOAD_URL.format(picked["id"], picked["accesskey"]))
    lrc = base64.b64decode(payload["content"]).decode("utf-8", errors="replace").lstrip("\ufeff")
    lines = (re.sub(r"^(\[[^\]]*\])+", "", line).strip() for line in lrc.splitlines())
    return "\n".join(line for line in lines if line) or None


def washed(lyrics, title, artist):
    """Drop KuGou's non-lyric header and promo lines.

    KuGou LRC bodies open with a few metadata lines — a "title - artist" line,
    词/曲 credits, sometimes a free-form comment — recognizable only by content.
    Scan the first few lines and cut through the LAST one that looks like
    metadata, so comment lines sitting above a title/credit line fall with it.

    Title/artist lines count as metadata only when the scanned window also
    carries a credit line (real KuGou headers virtually always do), and a line
    that is EXACTLY the title only when it sits above the last credit line — a
    song whose opening lyric IS the title would otherwise lose its first line.
    """
    kept = [line for line in lyrics.splitlines() if not PROMO_PATTERN.search(line)]
    t, a = normalized(title), normalized(artist)

    window = kept[:HEADER_SCAN_LINES]
    credit_indices = [i for i, line in enumerate(window) if CREDIT_PATTERN.match(line)]
    last_credit = credit_indices[-1] if credit_indices else -1

    def is_metadata(index, line):
        if CREDIT_PATTERN.match(line):
            return True
        if not credit_indices:
            return False
        n = normalized(line)
        if n == t:
            return index < last_credit
        if n == a:
            return True
        if len(t) >= 6 and t in n:
            return True
        return len(a) >= 4 and a in n

    header = [i for i, line in enumerate(window) if is_metadata(i, line)]
    return "\n".join(kept[header[-1] + 1:] if header else kept) or None


def main():
    # UTF-8 out whatever the locale, though json.dumps escapes non-ASCII today.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if len(sys.argv) < 3:
        sys.exit(1)
    title, artist = sys.argv[-2], sys.argv[-1]

    try:
        song_hash = matched_hash(title, artist)
        raw = plain_lyrics(song_hash) if song_hash else None
        lyrics = washed(raw, title, artist) if raw else None
    except Exception:
        sys.exit(1)

    if not lyrics:
        sys.exit(1)
    print(json.dumps({
        "track_name": title,
        "artist_name": artist,
        "plain_lyrics": lyrics,
    }))


if __name__ == "__main__":
    main()
