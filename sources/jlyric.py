#!/usr/bin/env python3
"""j-lyric.net lyrics source for lyra.

Called with the track title and artist as the last two arguments; prints
LRCLib-shaped JSON ({track_name, artist_name, plain_lyrics}) on success and
exits 1 when no lyrics are found.

Flow: the detailed search form (kt=title, ka=artist, 中間一致) filters by
both fields server-side, then the first result whose title actually contains
the query is fetched and the lyrics are read from <p id="Lyric">. The page's
own title/artist are echoed back, so lyra caches the site's canonical naming.
"""
import html
import json
import re
import sys
import urllib.parse
import urllib.request

SEARCH_URL = "https://j-lyric.net/search.php?kt={}&ct=2&ka={}&ca=2"
TIMEOUT = 5

ENTRY_PATTERN = re.compile(
    r'<p class="mid"><a href="([^"]+)"[^>]*>(.*?)</a></p>\s*'
    r'<p class="sml">歌：<a[^>]*>(.*?)</a>',
    re.DOTALL,
)
LYRIC_PATTERN = re.compile(r'<p id="Lyric"[^>]*>(.*?)</p>', re.DOTALL)


def fetched(url):
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read().decode("utf-8", errors="replace")


def normalized(text):
    return re.sub(r"\s+", "", text).casefold()


def untagged(markup):
    return html.unescape(re.sub(r"<[^>]+>", "", markup)).strip()


def matched_entry(title, artist):
    query = SEARCH_URL.format(urllib.parse.quote(title), urllib.parse.quote(artist))
    # Search results may carry site-relative hrefs (/artist/.../l....html);
    # urljoin resolves those against the site origin and leaves absolute
    # URLs untouched, so urllib never sees an "unknown url type" path.
    entries = [
        (urllib.parse.urljoin("https://j-lyric.net/", url), untagged(t), untagged(a))
        for url, t, a in ENTRY_PATTERN.findall(fetched(query))
    ]
    return next((e for e in entries if normalized(title) in normalized(e[1])), None)


def plain_lyrics(url):
    match = LYRIC_PATTERN.search(fetched(url))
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

    try:
        entry = matched_entry(title, artist)
        lyrics = plain_lyrics(entry[0]) if entry else None
    except Exception:
        sys.exit(1)

    if not lyrics:
        sys.exit(1)
    print(json.dumps({
        "track_name": entry[1],
        "artist_name": entry[2],
        "plain_lyrics": lyrics,
    }))


if __name__ == "__main__":
    main()
