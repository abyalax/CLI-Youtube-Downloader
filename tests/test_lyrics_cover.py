"""
Unit tests for lyrics and cover art retrieval functionality.
"""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from cover_art import CoverArtRetriever
from lyrics import LyricsRetriever, save_lrc_file


class TestLyricsRetriever(unittest.TestCase):
    """Test lyrics retrieval functionality."""

    def setUp(self):
        """Set up test fixtures."""
        self.retriever = LyricsRetriever(
            enable_lyrics=True,
            sources=["lrclib", "youtube", "metadata"],
            language="en",
            timeout=10,
        )

    def test_normalize_metadata(self):
        """Test metadata normalization."""
        # Test basic normalization
        self.assertEqual(
            self.retriever._normalize_metadata("  Test Song  "), "test song"
        )

        # Test featured artist removal
        self.assertEqual(
            self.retriever._normalize_metadata("Song (feat. Artist)"), "song"
        )

        # Test different featured notation
        self.assertEqual(
            self.retriever._normalize_metadata("Song - feat Artist"), "song"
        )

    def test_plain_to_lrc(self):
        """Test plain lyrics to LRC conversion (no timestamps added)."""
        plain = "Line 1\nLine 2\nLine 3"
        lrc = self.retriever._plain_to_lrc(plain)
        self.assertEqual(lrc, "Line 1\nLine 2\nLine 3")
        # Verify no timestamps were added
        self.assertNotIn("[", lrc)

    def test_seconds_to_lrc_timestamp(self):
        """Test timestamp conversion."""
        # Test 0 seconds
        self.assertEqual(self.retriever._seconds_to_lrc_timestamp(0), "[00:00.00]")

        # Test 65.5 seconds
        self.assertEqual(self.retriever._seconds_to_lrc_timestamp(65.5), "[01:05.50]")

        # Test 3661.25 seconds
        self.assertEqual(
            self.retriever._seconds_to_lrc_timestamp(3661.25), "[61:01.25]"
        )

    @patch("urllib.request.urlopen")
    def test_get_lrclib_lyrics_success(self, mock_urlopen):
        """Test successful LRCLIB lyrics retrieval."""
        # Mock response
        mock_response = Mock()
        mock_response.status = 200
        mock_response.read.return_value = b'{"syncedLyrics": "[00:01.00]Test lyrics"}'
        mock_urlopen.return_value.__enter__.return_value = mock_response

        result, is_synced = self.retriever._get_lrclib_lyrics(
            "Test Song", "Test Artist"
        )

        self.assertEqual(result, "[00:01.00]Test lyrics")
        self.assertTrue(is_synced)

    @patch("urllib.request.urlopen")
    def test_get_lrclib_lyrics_plain_only(self, mock_urlopen):
        """Test LRCLIB with plain lyrics only."""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.read.return_value = (
            b'{"plainLyrics": "Plain lyrics\\nSecond line"}'
        )
        mock_urlopen.return_value.__enter__.return_value = mock_response

        result, is_synced = self.retriever._get_lrclib_lyrics(
            "Test Song", "Test Artist"
        )

        self.assertEqual(result, "Plain lyrics\nSecond line")
        self.assertFalse(is_synced)

    @patch("urllib.request.urlopen")
    def test_get_lrclib_lyrics_not_found(self, mock_urlopen):
        """Test LRCLIB when lyrics not found."""
        mock_response = Mock()
        mock_response.status = 404
        mock_urlopen.side_effect = Exception("HTTP Error 404")

        result, is_synced = self.retriever._get_lrclib_lyrics(
            "Test Song", "Test Artist"
        )

        self.assertIsNone(result)
        self.assertFalse(is_synced)

    def test_vtt_to_lrc(self):
        """Test VTT to LRC conversion."""
        vtt_content = """WEBVTT

00:00:01.500 --> 00:00:03.000
First line
Second line

00:00:05.000 --> 00:00:07.000
Third line
"""

        result = self.retriever._vtt_to_lrc(vtt_content)

        self.assertIsNotNone(result)
        self.assertIn("[00:01.50]First line", result)
        # The current implementation uses the start timestamp for all lines in a block
        self.assertIn("[00:05.00]Third line", result)

    def test_vtt_to_lrc_empty(self):
        """Test VTT to LRC with empty content."""
        result = self.retriever._vtt_to_lrc("")
        self.assertIsNone(result)

    def test_vtt_to_lrc_with_tags(self):
        """Test VTT to LRC with HTML tags."""
        vtt_content = """WEBVTT

00:00:01.000 --> 00:00:02.000
<b>Bold text</b>
<i>Italic text</i>
"""

        result = self.retriever._vtt_to_lrc(vtt_content)

        self.assertIsNotNone(result)
        self.assertNotIn("<b>", result)
        self.assertNotIn("</b>", result)
        self.assertIn("Bold text", result)

    def test_get_youtube_subtitles_none(self):
        """Test YouTube subtitle extraction when not available."""
        video_info = {}
        result, is_synced = self.retriever._get_youtube_subtitles(video_info)
        self.assertIsNone(result)
        self.assertFalse(is_synced)

    def test_get_metadata_lyrics(self):
        """Test metadata lyrics extraction."""
        video_info = {"lyrics": "[00:01.00]Metadata lyrics"}

        result, is_synced = self.retriever._get_metadata_lyrics(video_info)

        self.assertEqual(result, "[00:01.00]Metadata lyrics")
        self.assertTrue(is_synced)

    def test_get_metadata_lyrics_plain(self):
        """Test metadata lyrics extraction with plain lyrics from field."""
        video_info = {"description": "Plain lyrics in description"}

        result, is_synced = self.retriever._get_metadata_lyrics(video_info)

        # Description without clear lyric markers should return None
        self.assertIsNone(result)
        self.assertFalse(is_synced)

    def test_extract_lyrics_from_description_with_markers(self):
        """Test extracting lyrics from description with clear markers."""
        description = """Song Title by Artist

---
Lyrics:
First line of lyrics
Second line of lyrics
Third line of lyrics
---
Credits:
Produced by Producer"""

        result = self.retriever._extract_lyrics_from_description(description)

        self.assertIsNotNone(result)
        self.assertIn("First line of lyrics", result)
        self.assertIn("Second line of lyrics", result)
        self.assertIn("Third line of lyrics", result)
        self.assertNotIn("Credits", result)
        self.assertNotIn("Produced by", result)

    def test_extract_lyrics_from_description_mixed_content(self):
        """Test extracting lyrics from description with credits and links."""
        description = """Official Music Video

Lyrics:
Verse 1
Line 1
Line 2

Chorus
Line 3
Line 4

---
Follow me on Instagram: @artist
Twitter: @artist
Website: https://artist.com
Produced by Producer X
Directed by Director Y"""

        result = self.retriever._extract_lyrics_from_description(description)

        self.assertIsNotNone(result)
        self.assertIn("Verse 1", result)
        self.assertIn("Chorus", result)
        self.assertNotIn("Instagram", result)
        self.assertNotIn("Twitter", result)
        self.assertNotIn("https://", result)
        self.assertNotIn("Produced by", result)
        self.assertNotIn("Directed by", result)

    def test_extract_lyrics_from_description_no_markers(self):
        """Test that description without lyric markers returns None."""
        description = """Song description
Follow me on social media
Subscribe for more"""

        result = self.retriever._extract_lyrics_from_description(description)

        self.assertIsNone(result)

    def test_clean_lyrics_text(self):
        """Test cleaning lyrics text."""
        text = """Line 1
https://example.com
Line 2
@artist
Line 3
Produced by Producer
Line 4"""

        result = self.retriever._clean_lyrics_text(text)

        self.assertIn("Line 1", result)
        self.assertIn("Line 2", result)
        self.assertIn("Line 3", result)
        self.assertIn("Line 4", result)
        self.assertNotIn("https://", result)
        self.assertNotIn("@artist", result)
        self.assertNotIn("Produced by", result)

    def test_is_valid_lyrics(self):
        """Test lyrics validation."""
        # Valid lyrics with more words
        valid = """First line of lyrics here
Second line of lyrics here
Third line of lyrics here
Fourth line of lyrics here"""
        self.assertTrue(self.retriever._is_valid_lyrics(valid))

        # Too short
        too_short = "Line 1\nLine 2"
        self.assertFalse(self.retriever._is_valid_lyrics(too_short))

        # Too few words (not actual lyrics)
        too_few_words = "abc\ndef\nghi"
        self.assertFalse(self.retriever._is_valid_lyrics(too_few_words))

    def test_get_metadata_lyrics_none(self):
        """Test metadata lyrics extraction when not available."""
        video_info = {}

        result, is_synced = self.retriever._get_metadata_lyrics(video_info)

        self.assertIsNone(result)
        self.assertFalse(is_synced)

    def test_retrieve_lyrics_disabled(self):
        """Test lyrics retrieval when disabled."""
        retriever = LyricsRetriever(enable_lyrics=False)
        result = retriever.retrieve_lyrics("Title", "Artist")

        self.assertIsNone(result)


class TestCoverArtRetriever(unittest.TestCase):
    """Test cover art retrieval functionality."""

    def setUp(self):
        """Set up test fixtures."""
        self.retriever = CoverArtRetriever(
            enable_cover=True,
            timeout=10,
        )
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        """Clean up test fixtures."""
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_get_best_thumbnail_string(self):
        """Test thumbnail extraction with string."""
        video_info = {"thumbnail": "https://example.com/image.jpg"}

        result = self.retriever._get_best_thumbnail(video_info)

        self.assertEqual(result, "https://example.com/image.jpg")

    def test_get_best_thumbnail_list(self):
        """Test thumbnail extraction with list."""
        video_info = {
            "thumbnail": [
                {"url": "https://example.com/small.jpg", "width": 120, "height": 90},
                {"url": "https://example.com/large.jpg", "width": 1920, "height": 1080},
            ]
        }

        result = self.retriever._get_best_thumbnail(video_info)

        # The function should return the highest resolution thumbnail
        self.assertIsNotNone(result)
        self.assertIn("large.jpg", result)

    def test_get_best_thumbnail_none(self):
        """Test thumbnail extraction when not available."""
        video_info = {}

        result = self.retriever._get_best_thumbnail(video_info)

        self.assertIsNone(result)

    @patch("urllib.request.urlopen")
    def test_download_image_success(self, mock_urlopen):
        """Test successful image download."""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.read.return_value = (
            b"\x89PNG\r\n\x1a\n" + b"\x00" * 1000
        )  # Valid PNG header + data
        mock_urlopen.return_value.__enter__.return_value = mock_response

        output_path = Path(self.temp_dir) / "test.jpg"
        result = self.retriever._download_image(
            "https://example.com/image.jpg", output_path
        )

        self.assertTrue(result)
        self.assertTrue(output_path.exists())

    @patch("urllib.request.urlopen")
    def test_download_image_too_small(self, mock_urlopen):
        """Test image download when file is too small."""
        mock_response = Mock()
        mock_response.status = 200
        mock_response.read.return_value = b"\x00" * 50  # Too small
        mock_urlopen.return_value.__enter__.return_value = mock_response

        output_path = Path(self.temp_dir) / "test.jpg"
        result = self.retriever._download_image(
            "https://example.com/image.jpg", output_path
        )

        self.assertFalse(result)

    @patch("urllib.request.urlopen")
    def test_download_image_http_error(self, mock_urlopen):
        """Test image download with HTTP error."""
        mock_urlopen.side_effect = Exception("HTTP Error 404")

        output_path = Path(self.temp_dir) / "test.jpg"
        result = self.retriever._download_image(
            "https://example.com/image.jpg", output_path
        )

        self.assertFalse(result)

    def test_retrieve_cover_disabled(self):
        """Test cover retrieval when disabled."""
        retriever = CoverArtRetriever(enable_cover=False)
        video_info = {"thumbnail": "https://example.com/image.jpg"}
        output_path = Path(self.temp_dir) / "test.jpg"

        result = retriever.retrieve_cover(video_info, output_path)

        self.assertFalse(result)

    def test_retrieve_cover_already_exists(self):
        """Test cover retrieval when file already exists."""
        # Create existing file
        output_path = Path(self.temp_dir) / "test.jpg"
        output_path.write_text("existing")

        video_info = {"thumbnail": "https://example.com/image.jpg"}

        result = self.retriever.retrieve_cover(video_info, output_path, refresh=False)

        self.assertTrue(result)  # Should return True even though we didn't download


class TestSaveLrcFile(unittest.TestCase):
    """Test LRC file saving."""

    def setUp(self):
        """Set up test fixtures."""
        self.temp_dir = tempfile.mkdtemp()

    def tearDown(self):
        """Clean up test fixtures."""
        import shutil

        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_save_lrc_file_success(self):
        """Test successful LRC file save."""
        content = "[00:01.00]Test lyrics\n[00:02.00]Second line"
        output_path = Path(self.temp_dir) / "test.lrc"

        result = save_lrc_file(content, output_path)

        self.assertTrue(result)
        self.assertTrue(output_path.exists())

        # Verify content
        with open(output_path, "r", encoding="utf-8") as f:
            saved_content = f.read()
        self.assertEqual(saved_content, content)

    def test_save_lrc_file_unicode(self):
        """Test LRC file save with Unicode content."""
        content = "[00:01.00]Test  lyrics\n[00:02.00]Second line "
        output_path = Path(self.temp_dir) / "test_unicode.lrc"

        result = save_lrc_file(content, output_path)

        self.assertTrue(result)
        self.assertTrue(output_path.exists())

        # Verify content with proper encoding
        with open(output_path, "r", encoding="utf-8") as f:
            saved_content = f.read()
        self.assertEqual(saved_content, content)

    def test_save_lrc_file_creates_dir(self):
        """Test LRC file save creates parent directories."""
        content = "[00:01.00]Test lyrics"
        output_path = Path(self.temp_dir) / "subdir" / "test.lrc"

        result = save_lrc_file(content, output_path)

        self.assertTrue(result)
        self.assertTrue(output_path.exists())


if __name__ == "__main__":
    unittest.main()
