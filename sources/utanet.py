#!/usr/bin/env python3
"""uta-net.com lyrics source for lyra.

Called with the track title and artist as the last two arguments; prints
LRCLib-shaped JSON ({track_name, artist_name, plain_lyrics}) on success and
exits 1 when no lyrics are found.

uta-net sits behind Cloudflare bot protection that rejects the TLS
fingerprint of curl and Python's ssl stack (HTTP 403 regardless of headers)
while letting Apple's CFNetwork stack through — the TLS fingerprint is the
sole discriminator, no browser User-Agent needed (verified 2026-07). So the
HTTP layer is delegated to a tiny JXA (osascript) program fetching through
Foundation's NSData; macOS-only, like lyra itself.

Flow: the title search (Aselect=2) partial-matches server-side, and each
result row carries the song link, title, and artist. Same-titled covers are
listed under the covering artist, so BOTH title and artist must match the
queried track (width-, case-, and diacritic-folded, letters and numbers
only) before the song page is fetched and the lyrics are read from
<div id="kashi_area">. Up to MAX_SEARCH_PAGES result pages (200 rows each)
are scanned, so short titles buried under partial matches still resolve.
The row's own title/artist are echoed back, so lyra caches the site's
canonical naming.
"""
import html
import json
import re
import subprocess
import sys
import unicodedata
import urllib.parse

SEARCH_URL = "https://www.uta-net.com/search/?Aselect=2&Bselect=3&Keyword={}&pnum={}"
SONG_URL = "https://www.uta-net.com/song/{}/"
# A hit needs at most 3 sequential requests (up to MAX_SEARCH_PAGES search
# pages, then the song page); keep 3 x TIMEOUT within the dispatcher's
# SOURCE_TIMEOUT (12 s) so a slow but succeeding run finishes before the
# shared deadline kills it.
TIMEOUT = 4
# uta-net serves 200 rows per search page and sorts by reading, so an exact
# title can sit past page 1 when the query partial-matches many longer
# titles (single-character titles like 桜 hit 1000+ rows). Two pages cover
# the first 400 rows; more would not fit the request budget above.
MAX_SEARCH_PAGES = 2
PAGE_ROWS = 200

SONG_ID_PATTERN = re.compile(r'href="/song/(\d+)/"')
TITLE_PATTERN = re.compile(r'<span class="[^"]*songlist-title[^"]*">(.*?)</span>')
ARTIST_PATTERN = re.compile(r'href="/artist/\d+/"[^>]*>(.*?)</a>')
LYRIC_PATTERN = re.compile(r'<div id="kashi_area"[^>]*>(.*?)</div>', re.DOTALL)

JXA_FETCH = """
ObjC.import("Foundation");
function run(argv) {
    const data = $.NSData.dataWithContentsOfURL($.NSURL.URLWithString(argv[0]));
    if (!data.isNil()) $.NSFileHandle.fileHandleWithStandardOutput.writeData(data);
}
"""


def fetched(url):
    # check=True turns a JXA failure (syntax error, missing bridge) into an
    # exception instead of an empty page silently parsed as "no match".
    result = subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", JXA_FETCH, url],
        capture_output=True, timeout=TIMEOUT, check=True,
    )
    return result.stdout.decode("utf-8", errors="replace")


def match_key(text):
    """Case-, width-, and diacritic-insensitive key of letters and numbers.

    NFKD folds full-width forms (uta-net freely lists Ｑ＆Ａ / ＹＯＡＳＯＢＩ)
    and splits diacritics into combining marks, which fail isalnum() and drop
    out together with decorative punctuation. Kana voicing marks are kept,
    though — dropping them would equate titles differing only by dakuten /
    handakuten (はな vs ばな) and pick the wrong song.
    """
    return "".join(
        c for c in unicodedata.normalize("NFKD", text).casefold()
        if c.isalnum() or c in "\u3099\u309a"
    )


def untagged(markup):
    return html.unescape(re.sub(r"<[^>]+>", "", markup)).strip()


def page_entries(page_html):
    found = (
        (SONG_ID_PATTERN.search(row), TITLE_PATTERN.search(row), ARTIST_PATTERN.search(row))
        for row in page_html.split("<tr")[1:]
    )
    return [
        (int(i.group(1)), untagged(t.group(1)), untagged(a.group(1)))
        for i, t, a in found if i and t and a
    ]


def matched_row(title, artist):
    title_key, artist_key = match_key(title), match_key(artist)
    keyword = urllib.parse.quote(title.strip())
    for page in range(1, MAX_SEARCH_PAGES + 1):
        entries = page_entries(fetched(SEARCH_URL.format(keyword, page)))
        hit = next(
            (e for e in entries
             if match_key(e[1]) == title_key and match_key(e[2]) == artist_key),
            None,
        )
        if hit:
            return hit
        # A short page is the last one — no further rows exist to scan.
        if len(entries) < PAGE_ROWS:
            return None
    return None


def plain_lyrics(song_id):
    match = LYRIC_PATTERN.search(fetched(SONG_URL.format(song_id)))
    if not match:
        return None
    text = re.sub(r"<br\s*/?>", "\n", match.group(1))
    return html.unescape(re.sub(r"<[^>]+>", "", text)).strip() or None


def main():
    # UTF-8 out whatever the locale, though json.dumps escapes non-ASCII today.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    if len(sys.argv) < 3:
        sys.exit(1)
    title, artist = sys.argv[-2], sys.argv[-1]
    # Same-titled songs are common on uta-net (covers are listed under the
    # covering artist), so a lookup with no artist to discriminate on — or
    # no title to search for — is not answerable safely.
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
