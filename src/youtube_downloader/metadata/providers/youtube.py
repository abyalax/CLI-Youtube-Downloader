"""
YouTube metadata provider using yt-dlp.

Extracts all available metadata from YouTube including
video info, channel info, descriptions, tags, etc.
"""

from __future__ import annotations

import re

import yt_dlp

from youtube_downloader.metadata.models import TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class YouTubeMetadataProvider(MetadataProvider):
    """Extract metadata from YouTube using yt-dlp."""

    def get_provider_name(self) -> str:
        return "youtube"

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from YouTube video.

        Args:
            url: YouTube URL
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log(f"Extracting metadata from YouTube: {url}")

        try:
            ydl_opts = {"quiet": True, "no_warnings": True, "skip_download": True, "extract_flat": False}

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)

                if not info:
                    self._log("Failed to extract YouTube info")
                    return metadata

                # Extract all available metadata
                self._extract_basic_info(info, metadata)
                self._extract_album_info(info, metadata)
                self._extract_release_info(info, metadata)
                self._extract_credits(info, metadata)
                self._extract_channel_info(info, metadata)
                self._extract_descriptions_and_tags(info, metadata)
                self._extract_identifiers(info, metadata)
                self._extract_technical_info(info, metadata)
                self._extract_additional_info(info, metadata)

                self._log("YouTube metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting YouTube metadata: {e}", "error")

        return metadata

    def _extract_basic_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract basic track information."""
        # Title
        title = info.get("title") or info.get("alt_title")
        if title:
            metadata.update_field("title", title, self.get_provider_name())

        # Artist (from various fields)
        artist = info.get("artist") or info.get("creator") or info.get("track") or info.get("uploader")
        if artist:
            metadata.update_field("artist", artist, self.get_provider_name())

        # Featured artists (from title)
        if title:
            featured = self._extract_featured_artists(title)
            if featured:
                metadata.update_field("featured_artists", featured, self.get_provider_name())

        # Band (sometimes in artist field)
        if artist and "band" in artist.lower():
            metadata.update_field("band", artist, self.get_provider_name())

    def _extract_album_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract album information."""
        album = info.get("album")
        if album:
            metadata.update_field("album", album, self.get_provider_name())

        album_artist = info.get("album_artist")
        if album_artist:
            metadata.update_field("album_artist", album_artist, self.get_provider_name())

        # Track number (from track field)
        track = info.get("track")
        if track and isinstance(track, str):
            # Try to extract track number
            match = re.search(r"(\d+)", track)
            if match:
                metadata.update_field("track_number", int(match.group(1)), self.get_provider_name())

    def _extract_release_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract release date information."""
        release_date = info.get("release_date") or info.get("upload_date")
        if release_date:
            metadata.update_field("release_date", release_date, self.get_provider_name())
            # Extract year
            year_match = re.match(r"(\d{4})", release_date)
            if year_match:
                metadata.update_field("release_year", int(year_match.group(1)), self.get_provider_name())

    def _extract_credits(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract credit information."""
        # Check for composer, lyricist, producer in description or tags
        description = info.get("description", "")
        tags = info.get("tags", [])

        credits = self._extract_credits_from_text(description, tags)

        for credit_type, names in credits.items():
            if names and hasattr(metadata, credit_type):
                metadata.update_field(credit_type, names, self.get_provider_name())

    def _extract_credits_from_text(self, description: str, tags: list) -> dict[str, list]:
        """Extract credits from description and tags."""
        credits = {"composer": [], "lyricist": [], "producer": [], "arranger": [], "engineer": []}

        # Check description for credit patterns
        credit_patterns = {
            "composer": r"(?:composer|composed by|music by)[:\s]+([^\n,]+)",
            "lyricist": r"(?:lyricist|lyrics by|written by)[:\s]+([^\n,]+)",
            "producer": r"(?:producer|produced by)[:\s]+([^\n,]+)",
            "arranger": r"(?:arranger|arranged by)[:\s]+([^\n,]+)",
            "engineer": r"(?:engineer|engineered by|mix engineer|mastering engineer)[:\s]+([^\n,]+)",
        }

        for credit_type, pattern in credit_patterns.items():
            matches = re.findall(pattern, description, re.IGNORECASE)
            if matches:
                credits[credit_type] = [m.strip() for m in matches]

        return credits

    def _extract_channel_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract channel/uploader information."""
        channel = info.get("channel") or info.get("uploader")
        if channel:
            metadata.update_field("channel", channel, self.get_provider_name())

        channel_id = info.get("channel_id") or info.get("uploader_id")
        if channel_id:
            metadata.update_field("channel_id", channel_id, self.get_provider_name())

        uploader = info.get("uploader")
        if uploader:
            metadata.update_field("uploader", uploader, self.get_provider_name())

        uploader_id = info.get("uploader_id")
        if uploader_id:
            metadata.update_field("uploader_id", uploader_id, self.get_provider_name())

    def _extract_descriptions_and_tags(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract descriptions and tags."""
        description = info.get("description")
        if description:
            metadata.update_field("description", description, self.get_provider_name())

        tags = info.get("tags")
        if tags:
            metadata.update_field("tags", tags, self.get_provider_name())

        categories = info.get("categories")
        if categories:
            metadata.update_field("categories", categories, self.get_provider_name())

    def _extract_identifiers(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract various identifiers."""
        webpage_url = info.get("webpage_url") or info.get("url")
        if webpage_url:
            metadata.update_field("webpage_url", webpage_url, self.get_provider_name())

        video_id = info.get("id") or info.get("video_id")
        if video_id:
            metadata.update_field("video_id", video_id, self.get_provider_name())

        # Check for ISRC in description or metadata
        description = info.get("description", "")
        isrc_match = re.search(r"\b[A-Z]{2}-?\w{3}-?\d{2}-?\d{5}\b", description)
        if isrc_match:
            isrc = isrc_match.group(0).replace("-", "")
            metadata.update_field("isrc", isrc, self.get_provider_name())

    def _extract_technical_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract technical audio information."""
        duration = info.get("duration")
        if duration:
            metadata.update_field("duration", duration, self.get_provider_name())

        # Format info
        format_info = info.get("format") or {}
        if isinstance(format_info, dict):
            codec = format_info.get("vcodec") or format_info.get("acodec")
            if codec:
                metadata.update_field("codec", codec, self.get_provider_name())

            bitrate = format_info.get("tbr") or format_info.get("vbr") or format_info.get("abr")
            if bitrate:
                metadata.update_field("bitrate", int(bitrate), self.get_provider_name())

        # Audio-specific info
        audio_info = info.get("audio") or {}
        if isinstance(audio_info, dict):
            sample_rate = audio_info.get("asr")
            if sample_rate:
                metadata.update_field("sample_rate", sample_rate, self.get_provider_name())

            channels = audio_info.get("ac")
            if channels:
                metadata.update_field("channels", channels, self.get_provider_name())

    def _extract_additional_info(self, info: dict, metadata: TrackMetadata) -> None:
        """Extract additional metadata."""
        # Explicit content
        if info.get("age_limit", 0) >= 18:
            metadata.update_field("explicit", True, self.get_provider_name())
        else:
            metadata.update_field("explicit", False, self.get_provider_name())

        # Live content
        if info.get("was_live") or info.get("is_live"):
            metadata.update_field("live", True, self.get_provider_name())

        # Genre (from categories or tags)
        categories = info.get("categories", [])
        tags = info.get("tags", [])
        genre_candidates = categories + tags

        # Filter for likely genre terms
        genre_keywords = [
            "rock",
            "pop",
            "jazz",
            "classical",
            "electronic",
            "hip hop",
            "rap",
            "country",
            "blues",
            "metal",
            "indie",
            "folk",
            "r&b",
            "soul",
            "reggae",
            "punk",
            "alternative",
        ]
        genres = [g for g in genre_candidates if any(kw in g.lower() for kw in genre_keywords)]

        if genres:
            metadata.update_field("genre", genres, self.get_provider_name())

        # Cover art
        thumbnail = info.get("thumbnail")
        if thumbnail:
            metadata.update_field("cover_art_url", thumbnail, self.get_provider_name())
            metadata.update_field("has_cover_art", True, self.get_provider_name())
            metadata.update_field("cover_art_source", "youtube", self.get_provider_name())

    def _extract_featured_artists(self, title: str) -> list[str]:
        """Extract featured artists from title."""
        featured = []

        # Common patterns: "feat. Artist", "featuring Artist", "ft. Artist"
        patterns = [
            r"\(feat\.?\s+([^)]+)\)",
            r"\(featuring\s+([^)]+)\)",
            r"\(ft\.?\s+([^)]+)\)",
            r"feat\.?\s+([^,\n]+)",
            r"featuring\s+([^,\n]+)",
            r"ft\.?\s+([^,\n]+)",
        ]

        for pattern in patterns:
            matches = re.findall(pattern, title, re.IGNORECASE)
            for match in matches:
                # Clean up the artist name
                artist = match.strip()
                # Remove any trailing characters
                artist = re.sub(r"[,\)\]]+$", "", artist)
                if artist:
                    featured.append(artist)

        return featured
