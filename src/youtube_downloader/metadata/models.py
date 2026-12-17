"""
Core metadata models with provenance tracking.

This module defines the data structures for music metadata,
including field status tracking (found, not_found, ambiguous, unavailable)
and source provenance.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any


class FieldStatus(Enum):
    """Status of a metadata field."""

    FOUND = "found"
    NOT_FOUND = "not_found"
    AMBIGUOUS = "ambiguous"
    UNAVAILABLE = "unavailable"


@dataclass
class MetadataField:
    """
    A single metadata field with provenance tracking.

    Attributes:
        value: The field value (can be None if not found)
        status: The status of this field
        source: The source/provider that provided this value
        confidence: Confidence score (0.0 to 1.0) for ambiguous cases
        timestamp: When this field was populated
    """

    value: Any = None
    status: FieldStatus = FieldStatus.NOT_FOUND
    source: str | None = None
    confidence: float = 1.0
    timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "value": self.value,
            "status": self.status.value,
            "source": self.source,
            "confidence": self.confidence,
            "timestamp": self.timestamp.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> MetadataField:
        """Create from dictionary."""
        return cls(
            value=data.get("value"),
            status=FieldStatus(data.get("status", "not_found")),
            source=data.get("source"),
            confidence=data.get("confidence", 1.0),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now().isoformat())),
        )


@dataclass
class TrackMetadata:
    """
    Comprehensive music metadata for a track.

    All fields are MetadataField instances to track provenance and status.
    """

    # Basic track info
    title: MetadataField = field(default_factory=MetadataField)
    artist: MetadataField = field(default_factory=MetadataField)
    featured_artists: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    band: MetadataField = field(default_factory=MetadataField)

    # Album info
    album: MetadataField = field(default_factory=MetadataField)
    album_artist: MetadataField = field(default_factory=MetadataField)
    track_number: MetadataField = field(default_factory=MetadataField)
    total_tracks: MetadataField = field(default_factory=MetadataField)
    disc_number: MetadataField = field(default_factory=MetadataField)
    total_discs: MetadataField = field(default_factory=MetadataField)

    # Release info
    release_date: MetadataField = field(default_factory=MetadataField)
    release_year: MetadataField = field(default_factory=MetadataField)
    original_release_date: MetadataField = field(default_factory=MetadataField)
    original_release_year: MetadataField = field(default_factory=MetadataField)

    # Genre and style
    genre: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    style: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    mood: MetadataField = field(default_factory=lambda: MetadataField(value=[]))

    # Credits
    composer: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    lyricist: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    producer: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    arranger: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    engineer: MetadataField = field(default_factory=lambda: MetadataField(value=[]))

    # Label and catalog
    record_label: MetadataField = field(default_factory=MetadataField)
    catalog_number: MetadataField = field(default_factory=MetadataField)
    barcode: MetadataField = field(default_factory=MetadataField)
    isrc: MetadataField = field(default_factory=MetadataField)
    upc: MetadataField = field(default_factory=MetadataField)

    # Channel/artist info
    channel: MetadataField = field(default_factory=MetadataField)
    channel_id: MetadataField = field(default_factory=MetadataField)
    uploader: MetadataField = field(default_factory=MetadataField)
    uploader_id: MetadataField = field(default_factory=MetadataField)

    # Descriptions and tags
    description: MetadataField = field(default_factory=MetadataField)
    tags: MetadataField = field(default_factory=lambda: MetadataField(value=[]))
    categories: MetadataField = field(default_factory=lambda: MetadataField(value=[]))

    # URLs and identifiers
    webpage_url: MetadataField = field(default_factory=MetadataField)
    video_id: MetadataField = field(default_factory=MetadataField)
    musicbrainz_track_id: MetadataField = field(default_factory=MetadataField)
    musicbrainz_artist_id: MetadataField = field(default_factory=MetadataField)
    musicbrainz_album_id: MetadataField = field(default_factory=MetadataField)
    musicbrainz_release_group_id: MetadataField = field(default_factory=MetadataField)
    discogs_track_id: MetadataField = field(default_factory=MetadataField)
    discogs_master_id: MetadataField = field(default_factory=MetadataField)
    spotify_id: MetadataField = field(default_factory=MetadataField)
    spotify_album_id: MetadataField = field(default_factory=MetadataField)
    apple_music_id: MetadataField = field(default_factory=MetadataField)
    itunes_id: MetadataField = field(default_factory=MetadataField)
    lastfm_track_id: MetadataField = field(default_factory=MetadataField)
    wikidata_id: MetadataField = field(default_factory=MetadataField)
    acoustid_id: MetadataField = field(default_factory=MetadataField)

    # Technical audio properties
    duration: MetadataField = field(default_factory=MetadataField)
    codec: MetadataField = field(default_factory=MetadataField)
    bitrate: MetadataField = field(default_factory=MetadataField)
    sample_rate: MetadataField = field(default_factory=MetadataField)
    channels: MetadataField = field(default_factory=MetadataField)
    bpm: MetadataField = field(default_factory=MetadataField)
    musical_key: MetadataField = field(default_factory=MetadataField)
    loudness: MetadataField = field(default_factory=MetadataField)
    replaygain_track_gain: MetadataField = field(default_factory=MetadataField)
    replaygain_album_gain: MetadataField = field(default_factory=MetadataField)

    # Additional metadata
    explicit: MetadataField = field(default_factory=MetadataField)
    live: MetadataField = field(default_factory=MetadataField)
    instrumental: MetadataField = field(default_factory=MetadataField)
    acoustic: MetadataField = field(default_factory=MetadataField)

    # Lyrics (reference only, not the full lyrics text)
    has_lyrics: MetadataField = field(default_factory=MetadataField)
    lyrics_source: MetadataField = field(default_factory=MetadataField)

    # Cover art info (reference only, not the image data)
    has_cover_art: MetadataField = field(default_factory=MetadataField)
    cover_art_url: MetadataField = field(default_factory=MetadataField)
    cover_art_source: MetadataField = field(default_factory=MetadataField)

    # Enrichment metadata
    enrichment_sources_attempted: list[str] = field(default_factory=list)
    enrichment_timestamp: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, MetadataField):
                result[key] = value.to_dict()
            elif isinstance(value, list):
                result[key] = value
            elif isinstance(value, datetime):
                result[key] = value.isoformat()
            else:
                result[key] = value
        return result

    @classmethod
    def from_dict(cls, data: dict) -> TrackMetadata:
        """Create from dictionary."""
        instance = cls()
        for key, value in data.items():
            if hasattr(instance, key):
                if isinstance(value, dict) and "status" in value:
                    setattr(instance, key, MetadataField.from_dict(value))
                elif isinstance(value, list):
                    setattr(instance, key, value)
                elif key == "enrichment_timestamp":
                    setattr(instance, key, datetime.fromisoformat(value))
                else:
                    setattr(instance, key, value)
        return instance

    def update_field(self, field_name: str, value: Any, source: str, confidence: float = 1.0) -> None:
        """
        Update a metadata field with a new value.

        Args:
            field_name: Name of the field to update
            value: New value for the field
            source: Source/provider of this value
            confidence: Confidence score (0.0 to 1.0)
        """
        if hasattr(self, field_name):
            field = getattr(self, field_name)
            if isinstance(field, MetadataField):
                field.value = value
                field.status = FieldStatus.FOUND if value is not None else FieldStatus.NOT_FOUND
                field.source = source
                field.confidence = confidence
                field.timestamp = datetime.now()

    def mark_field_not_found(self, field_name: str, source: str) -> None:
        """
        Mark a field as not found from a specific source.

        Args:
            field_name: Name of the field
            source: Source that was checked
        """
        if hasattr(self, field_name):
            field = getattr(self, field_name)
            if isinstance(field, MetadataField):
                if field.status == FieldStatus.NOT_FOUND:
                    field.source = source
                    field.timestamp = datetime.now()

    def get_field_display(self, field_name: str) -> str:
        """
        Get a human-readable display string for a field.

        Args:
            field_name: Name of the field

        Returns:
            Display string (value or "Not Found")
        """
        if hasattr(self, field_name):
            field = getattr(self, field_name)
            if isinstance(field, MetadataField):
                if field.status == FieldStatus.FOUND and field.value is not None:
                    return str(field.value)
                elif field.status == FieldStatus.AMBIGUOUS:
                    return f"Ambiguous: {field.value} (confidence: {field.confidence:.2f})"
                else:
                    return "Not Found"
        return "Not Found"

    def get_summary(self) -> dict:
        """
        Get a summary of found vs not found fields.

        Returns:
            Dictionary with counts and lists
        """
        fields = {}
        found = []
        not_found = []
        ambiguous = []

        for key, value in self.__dict__.items():
            if isinstance(value, MetadataField):
                fields[key] = value.status
                if value.status == FieldStatus.FOUND:
                    found.append(key)
                elif value.status == FieldStatus.NOT_FOUND:
                    not_found.append(key)
                elif value.status == FieldStatus.AMBIGUOUS:
                    ambiguous.append(key)

        return {
            "total_fields": len(fields),
            "found_count": len(found),
            "not_found_count": len(not_found),
            "ambiguous_count": len(ambiguous),
            "found_fields": found,
            "not_found_fields": not_found,
            "ambiguous_fields": ambiguous,
        }
