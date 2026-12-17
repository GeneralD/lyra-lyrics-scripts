#!/usr/bin/env python3
"""JOYSOUND lyrics source for lyra.

Called with the track title and artist as the last two arguments; prints
LRCLib-shaped JSON ({track_name, artist_name, plain_lyrics}) on success and
exits 1 when no lyrics are found.

JOYSOUND is a karaoke catalog, so its Japanese coverage is broad and its
lyrics are the licensed text. Two keyless endpoints, no browser TLS needed:

- The song search page (match=2 is the exact-title mode) is server-rendered,
  and every result row carries data-tracking-* attributes with the navi
  group id, title, and artist — no HTML tree walking required.
- The lyric endpoint is the JSON API behind the site's song pages: a POST of
  the navi group id with the X-JSP-APP-NAME header the web client sends
  (the same call the Lyrics Master desktop app makes, observed 2026-12).

Same-titled covers are common, so the artist must match too: an exact
width-, case-, and diacritic-folded match wins, and otherwise the two
credits must share one complete artist after splitting at collaboration
markers (JOYSOUND credits "X feat.Y" where players say "X"). A bare
substring is never enough — "AiRI" sits inside "My Hair is Bad" once
punctuation and spaces fold away.
The row's own title/artist are echoed back, so lyra caches the site's
canonical naming.
"""
import html
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

SEARCH_URL = "https://www.joysound.com/web/search/song?match=2&keyword={}&page={}"
LYRIC_URL = "https://mspxy.joysound.com/Common/Lyric"
LYRIC_BODY = "kind=naviGroupId&selSongNo={}&interactionFlg=0&apiVer=1.0"
APP_NAME = "0000800"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/17.0 Safari/605.1.15"
)
# A hit needs at most 3 sequential requests (up to MAX_SEARCH_PAGES search
# pages, then the lyric call); keep 3 x TIMEOUT within the dispatcher's
# SOURCE_TIMEOUT (12 s) so a slow but succeeding run finishes before the
# shared deadline kills it.
TIMEOUT = 4
MAX_SEARCH_PAGES = 2

ROW_PATTERN = re.compile(
    r'data-tracking-navi_gid="(\d+)"[^>]*?'
    r'data-tracking-title="([^"]*)"[^>]*?'
    r'data-tracking-artist="([^"]*)"'
)
# Collaboration markers between complete artist names, matched after NFKC so
# full-width forms fold in. Comma and slash are left out on purpose: they
# occur inside single names ("AC/DC").
CREDIT_SEPARATOR = re.compile(
    r"\b(?:feat|ft|featuring|with|vs)\b\.?|[×&、]", re.IGNORECASE
)


def fetched(request):
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read().decode("utf-8", errors="replace")


def match_key(text):
    """Case-, width-, and diacritic-insensitive key of letters and numbers.

    Kana voicing marks survive the NFKD split so はな and ばな stay distinct.
    """
    return "".join(
        c for c in unicodedata.normalize("NFKD", text).casefold()
        if c.isalnum() or c in "\u3099\u309a"
    )


def parsed_rows(markup):
    """(navi group id, title, artist) per result row, first occurrence kept."""
    rows = dict.fromkeys(
        (gid, html.unescape(t), html.unescape(a)) for gid, t, a in ROW_PATTERN.findall(markup)
    )
    return list(rows)


def page_rows(title, page):
    url = SEARCH_URL.format(urllib.parse.quote(title.strip()), page)
    return parsed_rows(fetched(urllib.request.Request(url, headers={"User-Agent": USER_AGENT})))


def credit_keys(credit):
    """Match keys of each complete artist in a credit, split at collaborations."""
    parts = CREDIT_SEPARATOR.split(unicodedata.normalize("NFKC", credit))
    return {key for key in map(match_key, parts) if key}


def artist_rank(queried, listed):
    """2 for the same artist, 1 when the credits share a complete artist, else 0."""
    if match_key(queried) == match_key(listed):
        return 2
    return 1 if credit_keys(queried) & credit_keys(listed) else 0


def matched_row(title, artist):
    title_key = match_key(title)
    ranked = []
    for page in range(1, MAX_SEARCH_PAGES + 1):
        rows = page_rows(title, page)
        ranked += [
            (artist_rank(artist, row[2]), row)
            for row in rows if match_key(row[1]) == title_key
        ]
        if any(rank == 2 for rank, _ in ranked) or not rows:
            break
    best = max(ranked, key=lambda pair: pair[0], default=(0, None))
    return best[1] if best[0] else None


def plain_lyrics(navi_group_id):
    request = urllib.request.Request(
        LYRIC_URL,
        data=LYRIC_BODY.format(navi_group_id).encode("ascii"),
        headers={"User-Agent": USER_AGENT, "X-JSP-APP-NAME": APP_NAME},
        method="POST",
    )
    return lyric_text(json.loads(fetched(request)))


def lyric_text(payload):
    """The first non-blank lyric in a Lyric API payload, or None."""
    if not isinstance(payload, dict):
        return None
    entries = payload.get("lyricList")
    if not isinstance(entries, list):
        return None
    texts = (e.get("lyric") for e in entries if isinstance(e, dict))
    return next((t.strip() for t in texts if isinstance(t, str) and t.strip()), None)


def main():
    # UTF-8 out whatever the locale, though json.dumps escapes non-ASCII today.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if len(sys.argv) < 3:
        sys.exit(1)
    title, artist = sys.argv[-2], sys.argv[-1]
    # Without an artist the many same-titled covers cannot be told apart.
    if not match_key(title) or not match_key(artist):
        sys.exit(1)

    try:
        row = matched_row(title, artist)
        lyrics = plain_lyrics(row[0]) if row else None
    except Exception:
        sys.exit(1)

    if not lyrics:
        sys.exit(1)
    print(json.dumps({
        "track_name": row[1],
        "artist_name": row[2],
        "plain_lyrics": lyrics,
    }))


if __name__ == "__main__":
    main()
