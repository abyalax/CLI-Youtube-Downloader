"""
Lyrics retrieval module with multiple sources and fallback strategy.
Supports LRCLIB API, YouTube subtitles, and embedded metadata.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


class LyricsRetriever:
    """Retrieves synchronized and plain lyrics from multiple sources."""

    def __init__(
        self,
        enable_lyrics: bool = True,
        sources: list[str] | None = None,
        language: str = "en",
        timeout: int = 10,
        log_callback=None,
    ):
        """
        Initialize lyrics retriever.

        Args:
            enable_lyrics: Whether to retrieve lyrics
            sources: List of source priorities (default: ["lrclib", "youtube", "metadata"])
            language: Preferred language for subtitles
            timeout: HTTP request timeout in seconds
            log_callback: Optional callback for logging
        """
        self.enable_lyrics = enable_lyrics
        self.sources = sources or ["lrclib", "youtube", "metadata"]
        self.language = language
        self.timeout = timeout
        self.log_callback = log_callback

    def _log(self, message: str):
        """Log message if callback is available."""
        if self.log_callback:
            self.log_callback(message, "lyrics")

    def retrieve_lyrics(
        self,
        title: str,
        artist: str,
        album: str | None = None,
        duration: float | None = None,
        video_info: dict | None = None,
    ) -> str | None:
        """
        Retrieve lyrics from configured sources with fallback.

        Args:
            title: Song title
            artist: Artist name
            album: Album name (optional)
            duration: Duration in seconds (optional)
            video_info: yt-dlp video info dict (optional)

        Returns:
            Tuple of (lyrics string, is_synchronized) or None
        """
        if not self.enable_lyrics:
            return None

        normalized_title = self._normalize_metadata(title)
        normalized_artist = self._normalize_metadata(artist)

        for source in self.sources:
            try:
                self._log(f"Trying lyrics source: {source}")

                if source == "lrclib":
                    lyrics, is_synced = self._get_lrclib_lyrics(
                        normalized_title, normalized_artist, album, duration
                    )
                    if lyrics:
                        self._log(f"Retrieved lyrics from LRCLIB (synced: {is_synced})")
                        return lyrics, is_synced

                elif source == "youtube" and video_info:
                    lyrics, is_synced = self._get_youtube_subtitles(video_info)
                    if lyrics:
                        self._log(
                            f"Retrieved lyrics from YouTube subtitles (synced: {is_synced})"
                        )
                        return lyrics, is_synced

                elif source == "metadata" and video_info:
                    lyrics, is_synced = self._get_metadata_lyrics(video_info)
                    if lyrics:
                        self._log(
                            f"Retrieved lyrics from metadata (synced: {is_synced})"
                        )
                        return lyrics, is_synced

            except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
                self._log(f"Error retrieving from {source}: {e!s}")
                continue

        self._log("No lyrics found from any source")
        return None

    def _normalize_metadata(self, text: str) -> str:
        """Normalize metadata for better matching."""
        if not text:
            return ""
        # Remove extra whitespace
        text = re.sub(r"\s+", " ", text.strip())
        # Remove common featured artist notation
        text = re.sub(r"\s*\(feat\.?\s[^)]+\)", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*-\sfeat\.?\s.*$", "", text, flags=re.IGNORECASE)
        return text.lower()

    def _get_lrclib_lyrics(
        self,
        title: str,
        artist: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> tuple[str | None, bool]:
        """
        Retrieve lyrics from LRCLIB API.

        Docs: https://lrclib.net/docs

        Returns:
            Tuple of (lyrics string, is_synchronized)
        """
        base_url = "https://lrclib.net/api"

        # Try exact match first
        params = {
            "track_name": title,
            "artist_name": artist,
        }
        if album:
            params["album_name"] = album
        if duration:
            params["duration"] = int(duration)

        query_string = urllib.parse.urlencode(params)
        url = f"{base_url}/get?{query_string}"

        try:
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    data = response.read().decode("utf-8")
                    if data:
                        # Try to parse as JSON
                        import json

                        result = json.loads(data)
                        if isinstance(result, dict):
                            # Prefer synced lyrics
                            if result.get("syncedLyrics"):
                                return result["syncedLyrics"], True
                            elif result.get("plainLyrics"):
                                # Convert plain lyrics to LRC (no timestamps)
                                return self._plain_to_lrc(result["plainLyrics"]), False
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Try search instead
                return self._lrclib_search(title, artist, album, duration)
            self._log(f"LRCLIB HTTP error: {e.code}")
        except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
            self._log(f"LRCLIB request error: {e!s}")

        return None, False

    def _lrclib_search(
        self,
        title: str,
        artist: str,
        album: str | None = None,
        duration: float | None = None,
    ) -> tuple[str | None, bool]:
        """Search LRCLIB and find best match.

        Returns:
            Tuple of (lyrics string, is_synchronized)
        """
        query = f"{artist} {title}"
        encoded_query = urllib.parse.quote(query)
        url = f"https://lrclib.net/api/search?q={encoded_query}"

        try:
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    data = response.read().decode("utf-8")
                    import json

                    results = json.loads(data)

                    if isinstance(results, list) and results:
                        # Find best match by duration if available
                        if duration:
                            for result in results:
                                result_duration = result.get("duration")
                                if (
                                    result_duration
                                    and abs(result_duration - duration) < 5
                                ):
                                    if result.get("syncedLyrics"):
                                        return result["syncedLyrics"], True
                                    elif result.get("plainLyrics"):
                                        return self._plain_to_lrc(
                                            result["plainLyrics"]
                                        ), False

                        # Fall back to first result
                        first = results[0]
                        if first.get("syncedLyrics"):
                            return first["syncedLyrics"], True
                        elif first.get("plainLyrics"):
                            return self._plain_to_lrc(first["plainLyrics"]), False

        except (urllib.error.URLError, json.JSONDecodeError, OSError) as e:
            self._log(f"LRCLIB search error: {e!s}")

        return None, False

    def _plain_to_lrc(self, plain_lyrics: str) -> str:
        """Convert plain lyrics to LRC format (no timestamps)."""
        lines = plain_lyrics.strip().split("\n")
        return "\n".join(line.strip() for line in lines if line.strip())

    def _get_youtube_subtitles(self, video_info: dict) -> tuple[str | None, bool]:
        """
        Extract and convert YouTube subtitles to LRC format.

        Uses yt-dlp's subtitle extraction capabilities.

        Returns:
            Tuple of (lyrics string, is_synchronized)
        """
        try:
            import yt_dlp

            url = video_info.get("webpage_url") or video_info.get("url")
            if not url:
                return None, False

            # Configure yt-dlp to download subtitles only
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "writesubtitles": True,
                "subtitleslangs": [self.language, "en"],
                "skip_download": True,
                "subtitlesformat": "vtt",
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

                if not info:
                    return None, False

                subtitles = info.get("subtitles", {})
                auto_captions = info.get("automatic_captions", {})

                # Prefer manual subtitles over auto-generated
                all_subs = {}
                all_subs.update(subtitles)
                all_subs.update(auto_captions)

                # Try preferred language first
                for lang in [self.language, "en"]:
                    if lang in all_subs:
                        sub_data = all_subs[lang]
                        if isinstance(sub_data, list) and sub_data:
                            # Get first available subtitle
                            sub_url = sub_data[0].get("url")
                            if sub_url:
                                vtt_content = self._download_subtitle(sub_url)
                                if vtt_content:
                                    lrc_content = self._vtt_to_lrc(vtt_content)
                                    if lrc_content:
                                        return lrc_content, True

        except (urllib.error.URLError, OSError) as e:
            self._log(f"YouTube subtitle error: {e!s}")

        return None, False

    def _download_subtitle(self, url: str) -> str | None:
        """Download subtitle content from URL."""
        try:
            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    return response.read().decode("utf-8")
        except (urllib.error.URLError, OSError) as e:
            self._log(f"Subtitle download error: {e!s}")

        return None

    def _vtt_to_lrc(self, vtt_content: str) -> str | None:
        """
        Convert WebVTT subtitle format to LRC format.

        VTT format:
        WEBVTT

        00:00:00.500 --> 00:00:03.000
        Line 1
        Line 2

        LRC format:
        [00:00.50]Line 1
        [00:03.00]Line 2
        """
        try:
            lines = vtt_content.split("\n")
            lrc_lines = []
            current_timestamp = None

            for line in lines:
                line = line.strip()

                # Skip WEBVTT header and empty lines
                if not line or line.startswith(("WEBVTT", "NOTE")):
                    continue

                # Parse timestamp line
                if "-->" in line:
                    # Extract start timestamp
                    match = re.search(r"(\d{2}):(\d{2}):(\d{2})\.(\d{3})", line)
                    if match:
                        hours = int(match.group(1))
                        minutes = int(match.group(2))
                        seconds = int(match.group(3))
                        millis = int(match.group(4))

                        # Convert to LRC format [mm:ss.xx]
                        total_seconds = (
                            hours * 3600 + minutes * 60 + seconds + millis / 1000
                        )
                        lrc_timestamp = self._seconds_to_lrc_timestamp(total_seconds)
                        current_timestamp = lrc_timestamp
                    continue

                # If we have a timestamp and this is text, add to LRC
                if current_timestamp and line and not re.match(r"^\d+$", line):
                    # Remove common subtitle artifacts
                    line = re.sub(r"<[^>]+>", "", line)  # Remove HTML tags
                    line = re.sub(r"\{[^}]+\}", "", line)  # Remove curly brace tags
                    line = re.sub(
                        r"\[.*?\]", "", line
                    )  # Remove bracket tags (except our LRC timestamp)
                    line = line.strip()

                    if line:
                        lrc_lines.append(f"{current_timestamp}{line}")
                        current_timestamp = None  # Reset for next block

            return "\n".join(lrc_lines) if lrc_lines else None

        except (ValueError, IndexError) as e:
            self._log(f"VTT to LRC conversion error: {e!s}")
            return None

    def _seconds_to_lrc_timestamp(self, seconds: float) -> str:
        """Convert seconds to LRC timestamp format [mm:ss.xx]."""
        minutes = int(seconds // 60)
        secs = seconds % 60
        return f"[{minutes:02d}:{secs:05.2f}]"

    def _get_metadata_lyrics(self, video_info: dict) -> tuple[str | None, bool]:
        """
        Extract lyrics from embedded metadata.

        Checks for lyrics fields in video metadata.
        For descriptions, only extracts lyrics if a clear lyric section can be identified.

        Returns:
            Tuple of (lyrics string, is_synchronized)
        """
        try:
            # First check for actual synchronized lyrics fields
            synced_fields = ["lyrics", "synced_lyrics"]
            for field in synced_fields:
                if field in video_info:
                    lyrics = video_info[field]
                    if lyrics and isinstance(lyrics, str):
                        # Check if it contains timestamp patterns (synced)
                        if re.search(r"\[\d{2}:\d{2}\.\d{2}\]", lyrics):
                            return lyrics, True
                        elif re.search(r"\[\d{2}:\d{2}\]", lyrics):
                            # Alternative timestamp format
                            return lyrics, True

            # As a last resort, try to extract lyrics from description
            # Only if a clear lyric section can be identified
            if "description" in video_info:
                description = video_info["description"]
                if description and isinstance(description, str):
                    extracted_lyrics = self._extract_lyrics_from_description(
                        description
                    )
                    if extracted_lyrics:
                        self._log("Extracted lyrics from description (last resort)")
                        return extracted_lyrics, False

        except (KeyError, TypeError) as e:
            self._log(f"Metadata lyrics extraction error: {e!s}")

        return None, False

    def _extract_lyrics_from_description(self, description: str) -> str | None:
        """
        Extract lyrics from YouTube description if clearly identifiable.

        This is a last-resort method. Only extracts lyrics if:
        - A clear lyric section can be identified (between markers)
        - The extracted content looks like lyrics (multiline, no credits/links)

        Strips: titles, headings, separators, production credits, cast, social links

        Args:
            description: YouTube video description

        Returns:
            Extracted lyrics or None if not clearly identifiable
        """
        if not description:
            return None

        # Common lyric section markers
        lyric_markers = [
            r"lyrics[:\s]*\n",
            r"lyric[:\s]*\n",
            r"[:：]lyrics?\s*\n",
            r"[\*\-―]+\s*lyrics?\s*[\*\-―]+\s*\n",
            r"###\s*lyrics?\s*###\s*\n",
            r"―+\s*lyrics?\s*―+\s*\n",
        ]

        # Try to find lyric section
        for marker in lyric_markers:
            match = re.search(marker, description, re.IGNORECASE)
            if match:
                # Extract content after the marker
                start_pos = match.end()
                remaining = description[start_pos:]

                # Find end of lyric section (next section marker or credits)
                end_patterns = [
                    r"\n---+\n",
                    r"\n===+\n",
                    r"\ncredit[s]?:",
                    r"\nfollow",
                    r"\nsubscribe",
                    r"\nsocial",
                    r"\ninstagram",
                    r"\ntwitter",
                    r"\nfacebook",
                    r"\nwebsite",
                    r"\nproduction",
                    r"\ndirected by",
                    r"\nproduced by",
                    r"\nmusic video",
                    r"\nofficial",
                ]

                end_pos = len(remaining)
                for pattern in end_patterns:
                    end_match = re.search(pattern, remaining, re.IGNORECASE)
                    if end_match:
                        end_pos = end_match.start()
                        break

                lyrics_candidate = remaining[:end_pos].strip()

                # Clean up the extracted lyrics
                cleaned_lyrics = self._clean_lyrics_text(lyrics_candidate)

                # Validate that it looks like lyrics
                if self._is_valid_lyrics(cleaned_lyrics):
                    return cleaned_lyrics

        return None

    def _clean_lyrics_text(self, text: str) -> str:
        """
        Clean extracted lyrics text by removing non-lyric content.

        Removes:
        - Timestamps (if present but not in LRC format)
        - HTML tags
        - URLs
        - Email addresses
        - Social media handles
        - Production credits
        - Empty lines

        Args:
            text: Raw lyrics text

        Returns:
            Cleaned lyrics text
        """
        if not text:
            return ""

        lines = text.split("\n")
        cleaned_lines = []

        # Patterns to skip
        skip_patterns = [
            r"^\s*https?://",  # URLs
            r"^\s*www\.",  # URLs starting with www
            r"^\s*[\w\.-]+@[\w\.-]+",  # Email addresses
            r"^\s*@[\w]+",  # Social media handles
            r"^\s*(credit|production|directed|produced|mixed|mastered|written|composed)",
            r"^\s*(follow|subscribe|like|share)",
            r"^\s*[\*\-―]+$",  # Separator lines
            r"^\s*$",  # Empty lines
        ]

        for line in lines:
            # Skip lines matching skip patterns
            skip = False
            for pattern in skip_patterns:
                if re.search(pattern, line, re.IGNORECASE):
                    skip = True
                    break

            if skip:
                continue

            # Remove HTML tags
            line = re.sub(r"<[^>]+>", "", line)

            # Remove leading/trailing whitespace
            line = line.strip()

            if line:
                cleaned_lines.append(line)

        return "\n".join(cleaned_lines)

    def _is_valid_lyrics(self, text: str) -> bool:
        """
        Validate that extracted text looks like lyrics.

        Criteria:
        - Has multiple lines (at least 3)
        - Lines are reasonably short (not paragraphs)
        - Not too short overall
        - Contains words (not just symbols)

        Args:
            text: Text to validate

        Returns:
            True if looks like lyrics, False otherwise
        """
        if not text:
            return False

        lines = text.split("\n")

        # Must have at least 3 lines
        if len(lines) < 3:
            return False

        # Check average line length (lyrics are typically short)
        avg_length = sum(len(line) for line in lines) / len(lines)
        if avg_length > 200:  # Too long, likely paragraphs
            return False

        # Check if lines contain actual words
        word_pattern = re.compile(r"\b[a-zA-Z]{2,}\b")
        word_count = sum(len(word_pattern.findall(line)) for line in lines)
        if word_count < 5:  # Too few words
            return False

        # Check that it's not just a single long line
        return not len(lines) < 3


def save_lrc_file(lrc_content: str, output_path: Path) -> bool:
    """
    Save LRC content to file.

    Args:
        lrc_content: LRC-formatted lyrics string
        output_path: Path to save the .lrc file

    Returns:
        True if successful, False otherwise
    """
    try:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(lrc_content)
        return True
    except OSError as e:
        print(f"Error saving LRC file: {e}")
        return False
