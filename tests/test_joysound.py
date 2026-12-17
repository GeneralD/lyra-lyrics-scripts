"""Hermetic tests for the JOYSOUND lyrics source's pure logic.

No network: search pages are fed as fixture markup and page_rows is stubbed,
so JOYSOUND's live HTML is never pinned beyond the data-tracking attributes
the source actually reads.
"""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

SOURCE = Path(__file__).resolve().parent.parent / "sources" / "joysound.py"
spec = importlib.util.spec_from_file_location("joysound", SOURCE)
joysound = importlib.util.module_from_spec(spec)
spec.loader.exec_module(joysound)


def row_markup(gid, title, artist):
    return (
        f'<button data-tracking-view="x" data-tracking-navi_gid="{gid}" '
        f'data-tracking-song_no="1" data-tracking-title="{title}" '
        f'data-tracking-artist="{artist}" data-tracking-artist_id="2">'
    )


class MatchKey(unittest.TestCase):
    def test_full_width_and_case_fold_together(self):
        self.assertEqual(joysound.match_key("ＹＯＡＳＯＢＩ"), joysound.match_key("yoasobi"))

    def test_diacritics_and_punctuation_drop_out(self):
        self.assertEqual(joysound.match_key("Beyoncé!"), "beyonce")

    def test_kana_voicing_marks_keep_titles_apart(self):
        self.assertNotEqual(joysound.match_key("はな"), joysound.match_key("ばな"))


class ArtistRank(unittest.TestCase):
    def test_same_artist_after_folding_is_exact(self):
        self.assertEqual(joysound.artist_rank("YOASOBI", "ＹＯＡＳＯＢＩ"), 2)

    def test_featured_credit_shares_the_lead_artist(self):
        self.assertEqual(joysound.artist_rank("WhiteFlame", "WhiteFlame feat.初音ミク"), 1)

    def test_featured_query_shares_the_listed_artist(self):
        self.assertEqual(joysound.artist_rank("WhiteFlame feat. 初音ミク", "WhiteFlame"), 1)

    def test_full_width_collaboration_marker_splits(self):
        self.assertEqual(joysound.artist_rank("Ado", "Ado＆まふまふ"), 1)

    def test_substring_inside_an_unrelated_name_is_no_match(self):
        self.assertEqual(joysound.artist_rank("AiRI", "My Hair is Bad"), 0)

    def test_marker_word_inside_a_name_does_not_split(self):
        self.assertEqual(joysound.artist_rank("Daft", "Daft Punk"), 0)

    def test_slash_inside_a_name_does_not_split(self):
        self.assertEqual(joysound.artist_rank("AC", "AC/DC"), 0)


class ParsedRows(unittest.TestCase):
    def test_rows_are_read_unescaped_and_deduplicated(self):
        markup = (
            row_markup("10", "Q&amp;A", "A &amp; B")
            + row_markup("10", "Q&amp;A", "A &amp; B")
            + row_markup("11", "桜", "コブクロ")
        )
        self.assertEqual(
            joysound.parsed_rows(markup),
            [("10", "Q&A", "A & B"), ("11", "桜", "コブクロ")],
        )

    def test_markup_without_rows_is_empty(self):
        self.assertEqual(joysound.parsed_rows("<html></html>"), [])


class MatchedRow(unittest.TestCase):
    def matched(self, pages, title="桜", artist="コブクロ"):
        with mock.patch.object(joysound, "page_rows", side_effect=pages) as stub:
            return joysound.matched_row(title, artist), stub.call_count

    def test_exact_artist_beats_an_earlier_shared_credit(self):
        rows = [("1", "桜", "コブクロ feat. X"), ("2", "桜", "コブクロ")]
        self.assertEqual(self.matched([rows]), (rows[1], 1))

    def test_title_must_match_exactly(self):
        self.assertEqual(self.matched([[("1", "桜坂", "コブクロ")], []]), (None, 2))

    def test_unrelated_artist_falls_through(self):
        rows = [("1", "運命", "My Hair is Bad")]
        self.assertEqual(self.matched([rows, []], "運命", "AiRI"), (None, 2))

    def test_second_page_is_scanned_for_the_exact_artist(self):
        first, second = [("1", "桜", "コブクロ & Y")], [("2", "桜", "コブクロ")]
        self.assertEqual(self.matched([first, second]), (second[0], 2))

    def test_shared_credit_is_used_when_no_exact_row_exists(self):
        rows = [("1", "桜", "コブクロ & Y")]
        self.assertEqual(self.matched([rows, []]), (rows[0], 2))


class LyricText(unittest.TestCase):
    def test_first_non_blank_lyric_is_stripped(self):
        payload = {"lyricList": [{"lyric": "  \n"}, {"lyric": "\n沈むように\n"}]}
        self.assertEqual(joysound.lyric_text(payload), "沈むように")

    def test_wrong_shapes_read_as_no_lyrics(self):
        for payload in (None, [], "x", {}, {"lyricList": None}, {"lyricList": "x"},
                        {"lyricList": ["x", {"lyric": 3}]}):
            with self.subTest(payload=payload):
                self.assertIsNone(joysound.lyric_text(payload))


if __name__ == "__main__":
    unittest.main()
