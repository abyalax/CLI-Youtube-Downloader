"""
Base provider class for metadata enrichment.

All metadata providers inherit from this class and implement
the extract_metadata method.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from youtube_downloader.metadata.models import TrackMetadata


class MetadataProvider(ABC):
    """
    Abstract base class for metadata providers.

    Each provider (MusicBrainz, Discogs, Spotify, etc.) implements
    the extract_metadata method to enrich a TrackMetadata object.
    """

    def __init__(self, timeout: int = 10, log_callback=None):
        """
        Initialize provider.

        Args:
            timeout: Request timeout in seconds
            log_callback: Optional callback for logging
        """
        self.timeout = timeout
        self.log_callback = log_callback
        self._rate_limit_delay = 0.5  # Default delay between requests

    def _log(self, message: str, level: str = "info") -> None:
        """Log message if callback is available."""
        if self.log_callback:
            self.log_callback(message, level)

    @abstractmethod
    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract and enrich metadata from this provider.

        Args:
            url: YouTube URL or identifier
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        pass

    @abstractmethod
    def get_provider_name(self) -> str:
        """Return the name of this provider."""
        pass

    def normalize_text(self, text: str) -> str:
        """
        Normalize text for better matching.

        Args:
            text: Text to normalize

        Returns:
            Normalized text
        """
        if not text:
            return ""
        import re

        # Remove extra whitespace
        text = re.sub(r"\s+", " ", text.strip())
        # Remove common featured artist notation
        text = re.sub(r"\s*\(feat\.?\s[^)]+\)", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*-\sfeat\.?\s.*$", "", text, flags=re.IGNORECASE)
        return text.lower()

    def extract_artist_from_title(self, title: str) -> tuple[str, str]:
        """
        Attempt to extract artist and track from title.

        Args:
            title: Track title (may include artist)

        Returns:
            Tuple of (artist, track)
        """
        if not title:
            return "", ""

        # Common patterns: "Artist - Track", "Artist: Track", "Artist Track"
        patterns = [
            r"^(.+?)\s*[-–:]\s*(.+)$",  # Artist - Track
            r"^(.+?)\s+(.+)$",  # Artist Track (space separated)
        ]

        import re

        for pattern in patterns:
            match = re.match(pattern, title, re.IGNORECASE)
            if match:
                artist = match.group(1).strip()
                track = match.group(2).strip()
                return artist, track

        return "", title

    def resolve_conflict(
        self,
        existing_value: Any,
        new_value: Any,
        existing_source: str,
        new_source: str,
        existing_confidence: float,
        new_confidence: float,
    ) -> tuple[Any, str, float]:
        """
        Resolve conflicts between existing and new metadata values.

        Args:
            existing_value: Current value
            new_value: New value from this provider
            existing_source: Source of existing value
            new_source: Source of new value
            existing_confidence: Confidence of existing value
            new_confidence: Confidence of new value

        Returns:
            Tuple of (resolved_value, resolved_source, resolved_confidence)
        """
        # If values are the same, keep existing
        if existing_value == new_value:
            return existing_value, existing_source, existing_confidence

        # If new value is None, keep existing
        if new_value is None:
            return existing_value, existing_source, existing_confidence

        # If existing value is None, use new
        if existing_value is None:
            return new_value, new_source, new_confidence

        # Compare confidence scores
        if new_confidence > existing_confidence:
            return new_value, new_source, new_confidence
        elif existing_confidence > new_confidence:
            return existing_value, existing_source, existing_confidence
        else:
            # Equal confidence - prefer more specific source
            # Define source priority (higher is better)
            source_priority = {
                "musicbrainz": 5,
                "discogs": 4,
                "spotify": 4,
                "apple_music": 4,
                "itunes": 4,
                "lastfm": 3,
                "wikidata": 3,
                "acoustid": 3,
                "youtube": 2,
                "metadata": 1,
            }

            existing_priority = source_priority.get(existing_source.lower(), 0)
            new_priority = source_priority.get(new_source.lower(), 0)

            if new_priority > existing_priority:
                return new_value, new_source, new_confidence
            else:
                return existing_value, existing_source, existing_confidence
