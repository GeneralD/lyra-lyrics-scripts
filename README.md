# lyra-lyrics-scripts

![lyra-lyrics-scripts](assets/hero.png)

![license](https://img.shields.io/badge/license-MIT-blue) ![python](https://img.shields.io/badge/python-3-blue) ![lyra](https://img.shields.io/badge/lyra-%E2%89%A52.36.0-lightgrey)

Lyrics sources for [lyra](https://github.com/GeneralD/lyra)'s custom fallback (`[lyrics] fallback_command`). A small dispatcher asks four Japanese and Chinese lyrics sites at once, and hands **every** answer to lyra, so the menu bar item can offer each one as a candidate.

These are starting points, not a product. lyra deliberately ships no code for any lyrics site; the scripts here are meant to be copied, edited and kept by you, and sites change without notice.

## Install

In one line (the clone stays in the current directory, so a later `git pull` shows updates):

```sh
git clone --depth 1 https://github.com/GeneralD/lyra-lyrics-scripts.git && ./lyra-lyrics-scripts/install.sh
```

Or step by step:

```sh
git clone https://github.com/GeneralD/lyra-lyrics-scripts.git
cd lyra-lyrics-scripts
./install.sh
```

`install.sh` copies `lyrics-fallback.py` and `sources/` into `$LYRA_CONFIG_DIR/scripts` (default `~/.config/lyra/scripts`). It never overwrites a file you already have, so an edited copy stays yours. It then prints the config to add:

```toml
[lyrics]
fallback_command = ["/usr/bin/python3", "$LYRA_CONFIG_DIR/scripts/lyrics-fallback.py"]
timeout_ms = 15_000
```

Needs lyra 2.36.0 or later (earlier versions do not read a `results` list) and `python3` (standard library only).

## What it does

| Source | Catalog |
|---|---|
| `sources/jlyric.py` | j-lyric.net |
| `sources/utanet.py` | uta-net.com |
| `sources/joysound.py` | JOYSOUND |
| `sources/kugou.py` | KuGou |

`lyrics-fallback.py` starts every source at once, waits until all have answered or `SOURCE_TIMEOUT` (12 s) has passed, and prints one JSON line, `{"results": [...]}`, one labelled entry per success, in the priority order of `SOURCES`. lyra uses the first one that passes its own match check automatically, and lists the rest in the menu bar item.

Because it waits for every source, one slow site costs up to `SOURCE_TIMEOUT` per lookup. Keep `timeout_ms` above it.

## Make it yours

- Reorder or drop sources: edit `SOURCES` (and `LABELS`) in `lyrics-fallback.py`.
- Add a source: drop a script in `sources/` and list it. A source takes the title and artist as its last two arguments, prints one JSON object (`track_name`, `artist_name`, and `plain_lyrics` or `synced_lyrics`) and exits non-zero for "no match". Any source also works on its own as `fallback_command`.
- Run the tests (no network, stub sources): `bash tests/run.sh`.

## Please read

The sources fetch pages at request time; no lyrics are stored here. Lyrics are copyrighted, and each site has its own terms of use. Use these scripts for your own listening, check the terms of the sites you enable, and drop a source if you are not comfortable with it.

## License

MIT, see [LICENSE](LICENSE).
