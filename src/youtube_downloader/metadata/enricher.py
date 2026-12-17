"""
Metadata enrichment orchestrator.

Coordinates multiple metadata providers, handles conflict resolution,
and provides a unified interface for metadata extraction and enrichment.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from youtube_downloader.metadata.models import TrackMetadata
from youtube_downloader.metadata.providers import (
    AcoustIDProvider,
    AudioPropertiesProvider,
    DiscogsProvider,
    LastFMProvider,
    MusicBrainzProvider,
    SpotifyProvider,
    WikidataProvider,
    YouTubeMetadataProvider,
)


class MetadataEnricher:
    """
    Orchestrates metadata extraction from multiple providers.

    Manages provider chain, conflict resolution, and enrichment strategy.
    """

    def __init__(
        self,
        timeout: int = 10,
        log_callback=None,
        provider_priority: list[str] | None = None,
        api_keys: dict[str, str] | None = None,
    ):
        """
        Initialize metadata enricher.

        Args:
            timeout: Request timeout in seconds
            log_callback: Optional callback for logging
            provider_priority: Ordered list of provider names to use
            api_keys: Dictionary of API keys for providers that need them
                      (e.g., {"spotify": {"client_id": "...", "client_secret": "..."},
                               "lastfm": "api_key",
                               "acoustid": "api_key"})
        """
        self.timeout = timeout
        self.log_callback = log_callback
        self.provider_priority = provider_priority or [
            "youtube",
            "musicbrainz",
            "discogs",
            "spotify",
            "lastfm",
            "wikidata",
        ]
        self.api_keys = api_keys or {}

        # Initialize providers
        self.providers = self._initialize_providers()

    def _log(self, message: str, level: str = "info") -> None:
        """Log message if callback is available."""
        if self.log_callback:
            self.log_callback(message, level)

    def _initialize_providers(self) -> dict[str, Any]:
        """Initialize metadata providers based on configuration."""
        providers = {}

        # YouTube (always available, no API key needed)
        providers["youtube"] = YouTubeMetadataProvider(timeout=self.timeout, log_callback=self.log_callback)

        # MusicBrainz (requires musicbrainzngs library)
        providers["musicbrainz"] = MusicBrainzProvider(timeout=self.timeout, log_callback=self.log_callback)

        # Discogs (requires discogs_client library)
        providers["discogs"] = DiscogsProvider(timeout=self.timeout, log_callback=self.log_callback)

        # Spotify (requires spotipy library and optional API keys)
        spotify_keys = self.api_keys.get("spotify", {})
        providers["spotify"] = SpotifyProvider(
            timeout=self.timeout,
            log_callback=self.log_callback,
            client_id=spotify_keys.get("client_id"),
            client_secret=spotify_keys.get("client_secret"),
        )

        # Last.fm (requires API key)
        providers["lastfm"] = LastFMProvider(
            timeout=self.timeout, log_callback=self.log_callback, api_key=self.api_keys.get("lastfm")
        )

        # Wikidata (no API key needed)
        providers["wikidata"] = WikidataProvider(timeout=self.timeout, log_callback=self.log_callback)

        # AcoustID (requires API key and audio file)
        providers["acoustid"] = AcoustIDProvider(
            timeout=self.timeout, log_callback=self.log_callback, api_key=self.api_keys.get("acoustid")
        )

        # Audio properties (requires audio file)
        providers["audio_properties"] = AudioPropertiesProvider(timeout=self.timeout, log_callback=self.log_callback)

        return providers

    def extract_metadata(
        self, url: str, audio_file: Path | None = None, providers_to_use: list[str] | None = None
    ) -> TrackMetadata:
        """
        Extract and enrich metadata from all configured providers.

        Args:
            url: YouTube URL
            audio_file: Optional path to downloaded audio file
            providers_to_use: List of provider names to use (default: all in priority order)

        Returns:
            Enriched TrackMetadata object
        """
        self._log(f"Starting metadata extraction for: {url}")

        # Initialize empty metadata
        metadata = TrackMetadata()

        # Determine which providers to use
        if providers_to_use:
            provider_list = [p for p in providers_to_use if p in self.providers]
        else:
            provider_list = [p for p in self.provider_priority if p in self.providers]

        # Enrichment requires audio file for some providers
        audio_providers = ["acoustid", "audio_properties"]

        # Process each provider in priority order
        for provider_name in provider_list:
            provider = self.providers.get(provider_name)
            if not provider:
                self._log(f"Provider not available: {provider_name}", "warning")
                continue

            # Skip audio-dependent providers if no audio file
            if provider_name in audio_providers and not audio_file:
                self._log(f"Skipping {provider_name} (no audio file provided)", "info")
                continue

            try:
                self._log(f"Enriching with provider: {provider_name}")
                metadata.enrichment_sources_attempted.append(provider_name)

                # Call provider-specific extraction
                if provider_name in audio_providers:
                    metadata = provider.extract_metadata(url, metadata, audio_file=audio_file)
                else:
                    metadata = provider.extract_metadata(url, metadata)

                self._log(f"Completed enrichment from: {provider_name}")

            except Exception as e:
                self._log(f"Error from provider {provider_name}: {e}", "error")
                continue

        # Mark remaining fields as not found
        self._mark_unchecked_fields(metadata, provider_list)

        # Update enrichment timestamp
        from datetime import datetime

        metadata.enrichment_timestamp = datetime.now()

        self._log("Metadata extraction complete")

        return metadata

    def _mark_unchecked_fields(self, metadata: TrackMetadata, checked_providers: list[str]) -> None:
        """
        Mark fields that weren't found as not found.

        Args:
            metadata: TrackMetadata object
            checked_providers: List of providers that were checked
        """
        # For now, we'll leave fields with their default NOT_FOUND status
        # This method can be enhanced to track which providers were checked for each field
        pass

    def extract_youtube_only(self, url: str) -> TrackMetadata:
        """
        Extract metadata from YouTube only (fast path).

        Args:
            url: YouTube URL

        Returns:
            TrackMetadata object with YouTube metadata only
        """
        self._log(f"Extracting YouTube-only metadata for: {url}")

        metadata = TrackMetadata()
        provider = self.providers.get("youtube")

        if provider:
            metadata = provider.extract_metadata(url, metadata)
            metadata.enrichment_sources_attempted.append("youtube")

        return metadata

    def enrich_existing_metadata(
        self, metadata: TrackMetadata, audio_file: Path | None = None, providers_to_use: list[str] | None = None
    ) -> TrackMetadata:
        """
        Enrich an existing TrackMetadata object.

        Args:
            metadata: Existing TrackMetadata object
            audio_file: Optional path to downloaded audio file
            providers_to_use: List of provider names to use

        Returns:
            Further enriched TrackMetadata object
        """
        self._log("Enriching existing metadata")

        # Determine which providers to use
        if providers_to_use:
            provider_list = [p for p in providers_to_use if p in self.providers]
        else:
            provider_list = [p for p in self.provider_priority if p in self.providers]

        # Skip YouTube if already enriched
        if "youtube" in metadata.enrichment_sources_attempted:
            provider_list = [p for p in provider_list if p != "youtube"]

        # Process each provider
        for provider_name in provider_list:
            provider = self.providers.get(provider_name)
            if not provider:
                continue

            # Skip audio-dependent providers if no audio file
            if provider_name in ["acoustid", "audio_properties"] and not audio_file:
                continue

            try:
                self._log(f"Enriching with provider: {provider_name}")
                metadata.enrichment_sources_attempted.append(provider_name)

                if provider_name in ["acoustid", "audio_properties"]:
                    metadata = provider.extract_metadata("", metadata, audio_file=audio_file)
                else:
                    metadata = provider.extract_metadata("", metadata)

            except Exception as e:
                self._log(f"Error from provider {provider_name}: {e}", "error")
                continue

        return metadata

    def save_metadata_json(self, metadata: TrackMetadata, output_path: Path) -> bool:
        """
        Save metadata to JSON file.

        Args:
            metadata: TrackMetadata object
            output_path: Path to save JSON file

        Returns:
            True if successful, False otherwise
        """
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(metadata.to_dict(), f, indent=2, ensure_ascii=False)

            self._log(f"Metadata saved to: {output_path}")
            return True

        except Exception as e:
            self._log(f"Error saving metadata JSON: {e}", "error")
            return False

    def load_metadata_json(self, input_path: Path) -> TrackMetadata | None:
        """
        Load metadata from JSON file.

        Args:
            input_path: Path to JSON file

        Returns:
            TrackMetadata object or None if failed
        """
        try:
            with open(input_path, encoding="utf-8") as f:
                data = json.load(f)

            metadata = TrackMetadata.from_dict(data)
            self._log(f"Metadata loaded from: {input_path}")
            return metadata

        except Exception as e:
            self._log(f"Error loading metadata JSON: {e}", "error")
            return None

    def generate_report(self, metadata: TrackMetadata) -> str:
        """
        Generate a human-readable metadata report.

        Args:
            metadata: TrackMetadata object

        Returns:
            Formatted report string
        """
        lines = []
        lines.append("=" * 60)
        lines.append("METADATA REPORT")
        lines.append("=" * 60)

        # Basic info
        lines.append("\n[BASIC INFORMATION]")
        lines.append(f"Title: {metadata.get_field_display('title')}")
        lines.append(f"Artist: {metadata.get_field_display('artist')}")
        lines.append(f"Featured Artists: {metadata.get_field_display('featured_artists')}")
        lines.append(f"Band: {metadata.get_field_display('band')}")

        # Album info
        lines.append("\n[ALBUM INFORMATION]")
        lines.append(f"Album: {metadata.get_field_display('album')}")
        lines.append(f"Album Artist: {metadata.get_field_display('album_artist')}")
        lines.append(f"Track Number: {metadata.get_field_display('track_number')}")
        lines.append(f"Total Tracks: {metadata.get_field_display('total_tracks')}")
        lines.append(f"Disc Number: {metadata.get_field_display('disc_number')}")
        lines.append(f"Total Discs: {metadata.get_field_display('total_discs')}")

        # Release info
        lines.append("\n[RELEASE INFORMATION]")
        lines.append(f"Release Date: {metadata.get_field_display('release_date')}")
        lines.append(f"Release Year: {metadata.get_field_display('release_year')}")
        lines.append(f"Original Release Date: {metadata.get_field_display('original_release_date')}")
        lines.append(f"Original Release Year: {metadata.get_field_display('original_release_year')}")

        # Genre and style
        lines.append("\n[GENRE AND STYLE]")
        lines.append(f"Genre: {metadata.get_field_display('genre')}")
        lines.append(f"Style: {metadata.get_field_display('style')}")
        lines.append(f"Mood: {metadata.get_field_display('mood')}")

        # Credits
        lines.append("\n[CREDITS]")
        lines.append(f"Composer: {metadata.get_field_display('composer')}")
        lines.append(f"Lyricist: {metadata.get_field_display('lyricist')}")
        lines.append(f"Producer: {metadata.get_field_display('producer')}")
        lines.append(f"Arranger: {metadata.get_field_display('arranger')}")
        lines.append(f"Engineer: {metadata.get_field_display('engineer')}")

        # Label and catalog
        lines.append("\n[LABEL AND CATALOG]")
        lines.append(f"Record Label: {metadata.get_field_display('record_label')}")
        lines.append(f"Catalog Number: {metadata.get_field_display('catalog_number')}")
        lines.append(f"Barcode: {metadata.get_field_display('barcode')}")
        lines.append(f"ISRC: {metadata.get_field_display('isrc')}")
        lines.append(f"UPC: {metadata.get_field_display('upc')}")

        # Channel info
        lines.append("\n[CHANNEL INFORMATION]")
        lines.append(f"Channel: {metadata.get_field_display('channel')}")
        lines.append(f"Channel ID: {metadata.get_field_display('channel_id')}")
        lines.append(f"Uploader: {metadata.get_field_display('uploader')}")
        lines.append(f"Uploader ID: {metadata.get_field_display('uploader_id')}")

        # Descriptions and tags
        lines.append("\n[DESCRIPTIONS AND TAGS]")
        lines.append(f"Description: {metadata.get_field_display('description')}")
        lines.append(f"Tags: {metadata.get_field_display('tags')}")
        lines.append(f"Categories: {metadata.get_field_display('categories')}")

        # Identifiers
        lines.append("\n[IDENTIFIERS]")
        lines.append(f"Video ID: {metadata.get_field_display('video_id')}")
        lines.append(f"MusicBrainz Track ID: {metadata.get_field_display('musicbrainz_track_id')}")
        lines.append(f"MusicBrainz Artist ID: {metadata.get_field_display('musicbrainz_artist_id')}")
        lines.append(f"MusicBrainz Album ID: {metadata.get_field_display('musicbrainz_album_id')}")
        lines.append(f"Discogs Track ID: {metadata.get_field_display('discogs_track_id')}")
        lines.append(f"Discogs Master ID: {metadata.get_field_display('discogs_master_id')}")
        lines.append(f"Spotify ID: {metadata.get_field_display('spotify_id')}")
        lines.append(f"Spotify Album ID: {metadata.get_field_display('spotify_album_id')}")
        lines.append(f"Last.fm Track ID: {metadata.get_field_display('lastfm_track_id')}")
        lines.append(f"Wikidata ID: {metadata.get_field_display('wikidata_id')}")
        lines.append(f"AcoustID: {metadata.get_field_display('acoustid_id')}")

        # Technical properties
        lines.append("\n[TECHNICAL AUDIO PROPERTIES]")
        lines.append(f"Duration: {metadata.get_field_display('duration')}")
        lines.append(f"Codec: {metadata.get_field_display('codec')}")
        lines.append(f"Bitrate: {metadata.get_field_display('bitrate')}")
        lines.append(f"Sample Rate: {metadata.get_field_display('sample_rate')}")
        lines.append(f"Channels: {metadata.get_field_display('channels')}")
        lines.append(f"BPM: {metadata.get_field_display('bpm')}")
        lines.append(f"Musical Key: {metadata.get_field_display('musical_key')}")
        lines.append(f"Loudness: {metadata.get_field_display('loudness')}")
        lines.append(f"ReplayGain Track Gain: {metadata.get_field_display('replaygain_track_gain')}")
        lines.append(f"ReplayGain Album Gain: {metadata.get_field_display('replaygain_album_gain')}")

        # Additional info
        lines.append("\n[ADDITIONAL INFORMATION]")
        lines.append(f"Explicit: {metadata.get_field_display('explicit')}")
        lines.append(f"Live: {metadata.get_field_display('live')}")
        lines.append(f"Instrumental: {metadata.get_field_display('instrumental')}")
        lines.append(f"Acoustic: {metadata.get_field_display('acoustic')}")

        # Enrichment info
        lines.append("\n[ENRICHMENT INFORMATION]")
        lines.append(f"Sources Attempted: {', '.join(metadata.enrichment_sources_attempted)}")
        lines.append(f"Enrichment Timestamp: {metadata.enrichment_timestamp.isoformat()}")

        # Summary
        summary = metadata.get_summary()
        lines.append("\n[SUMMARY]")
        lines.append(f"Total Fields: {summary['total_fields']}")
        lines.append(f"Found: {summary['found_count']}")
        lines.append(f"Not Found: {summary['not_found_count']}")
        lines.append(f"Ambiguous: {summary['ambiguous_count']}")

        lines.append("\n" + "=" * 60)

        return "\n".join(lines)
