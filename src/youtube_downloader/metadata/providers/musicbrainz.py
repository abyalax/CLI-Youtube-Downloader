"""
MusicBrainz metadata provider.

Uses the MusicBrainz API to enrich metadata with authoritative
music database information including ISRC, release dates, and credits.
"""

from __future__ import annotations

import time

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class MusicBrainzProvider(MetadataProvider):
    """Extract metadata from MusicBrainz."""

    def __init__(self, timeout: int = 10, log_callback=None):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 1.0  # MusicBrainz requires 1 second between requests
        self._client = None

    def get_provider_name(self) -> str:
        return "musicbrainz"

    def _get_client(self):
        """Get or create MusicBrainz client."""
        if self._client is None:
            try:
                import musicbrainzngs

                musicbrainzngs.set_useragent(
                    "youtube-downloader", "1.0.0", "https://github.com/abyalax/CLI-Youtube-Downloader"
                )
                self._client = musicbrainzngs
            except ImportError:
                self._log("musicbrainzngs library not available", "warning")
                return None
        return self._client

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from MusicBrainz.

        Args:
            url: YouTube URL (not used directly, we use existing metadata)
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log("Searching MusicBrainz for metadata")

        client = self._get_client()
        if not client:
            return metadata

        try:
            # Get basic info from existing metadata
            title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
            artist = metadata.artist.value if metadata.artist.status == FieldStatus.FOUND else None
            isrc = metadata.isrc.value if metadata.isrc.status == FieldStatus.FOUND else None

            # Try to find by ISRC first (most reliable)
            if isrc:
                self._log(f"Searching MusicBrainz by ISRC: {isrc}")
                self._search_by_isrc(isrc, metadata, client)
                time.sleep(self._rate_limit_delay)

            # If not found by ISRC, try by artist and title
            if not self._has_musicbrainz_ids(metadata) and title and artist:
                self._log(f"Searching MusicBrainz by artist/title: {artist} - {title}")
                self._search_by_artist_title(artist, title, metadata, client)
                time.sleep(self._rate_limit_delay)

            # If we have MusicBrainz IDs, fetch detailed info
            if metadata.musicbrainz_track_id.status == FieldStatus.FOUND:
                self._fetch_track_details(metadata, client)

            self._log("MusicBrainz metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting MusicBrainz metadata: {e}", "error")

        return metadata

    def _has_musicbrainz_ids(self, metadata: TrackMetadata) -> bool:
        """Check if we already have MusicBrainz IDs."""
        return (
            metadata.musicbrainz_track_id.status == FieldStatus.FOUND
            or metadata.musicbrainz_artist_id.status == FieldStatus.FOUND
            or metadata.musicbrainz_album_id.status == FieldStatus.FOUND
        )

    def _search_by_isrc(self, isrc: str, metadata: TrackMetadata, client) -> None:
        """Search MusicBrainz by ISRC."""
        try:
            result = client.get_recording_by_isrc(isrc)
            if result and "recording" in result:
                recording = result["recording"]
                self._process_recording(recording, metadata)
        except Exception as e:
            self._log(f"MusicBrainz ISRC search failed: {e}", "warning")

    def _search_by_artist_title(self, artist: str, title: str, metadata: TrackMetadata, client) -> None:
        """Search MusicBrainz by artist and title."""
        try:
            result = client.search_recordings(recording=title, artist=artist, limit=5)
            if result and "recording-list" in result:
                recordings = result["recording-list"]
                if recordings:
                    # Use the first result
                    self._process_recording(recordings[0], metadata)
        except Exception as e:
            self._log(f"MusicBrainz artist/title search failed: {e}", "warning")

    def _process_recording(self, recording: dict, metadata: TrackMetadata) -> None:
        """Process a MusicBrainz recording object."""
        # Recording ID
        mbid = recording.get("id")
        if mbid:
            metadata.update_field("musicbrainz_track_id", mbid, self.get_provider_name())

        # Title
        title = recording.get("title")
        if title and metadata.title.status != FieldStatus.FOUND:
            metadata.update_field("title", title, self.get_provider_name())

        # Artist credit
        artist_credits = recording.get("artist-credit", [])
        if artist_credits:
            artists = [ac.get("artist", {}).get("name", "") for ac in artist_credits if ac.get("artist")]
            if artists and metadata.artist.status != FieldStatus.FOUND:
                metadata.update_field("artist", ", ".join(artists), self.get_provider_name())

            # Artist IDs
            artist_ids = [ac.get("artist", {}).get("id") for ac in artist_credits if ac.get("artist")]
            if artist_ids:
                metadata.update_field("musicbrainz_artist_id", artist_ids[0], self.get_provider_name())

        # Release info
        releases = recording.get("release-list", [])
        if releases:
            # Use the first release
            release = releases[0]

            # Album
            album = release.get("title")
            if album and metadata.album.status != FieldStatus.FOUND:
                metadata.update_field("album", album, self.get_provider_name())

            # Release ID
            release_id = release.get("id")
            if release_id:
                metadata.update_field("musicbrainz_album_id", release_id, self.get_provider_name())

            # Release group ID
            release_group = release.get("release-group", {})
            release_group_id = release_group.get("id")
            if release_group_id:
                metadata.update_field("musicbrainz_release_group_id", release_group_id, self.get_provider_name())

            # Release date
            date = release.get("date")
            if date and metadata.release_date.status != FieldStatus.FOUND:
                metadata.update_field("release_date", date, self.get_provider_name())
                # Extract year
                import re

                year_match = re.match(r"(\d{4})", date)
                if year_match:
                    metadata.update_field("release_year", int(year_match.group(1)), self.get_provider_name())

            # Label
            label_info = release.get("label-info-list", [])
            if label_info:
                label = label_info[0].get("label", {}).get("name")
                if label and metadata.record_label.status != FieldStatus.FOUND:
                    metadata.update_field("record_label", label, self.get_provider_name())

            # Catalog number
            catalog_number = label_info[0].get("catalog-number") if label_info else None
            if catalog_number and metadata.catalog_number.status != FieldStatus.FOUND:
                metadata.update_field("catalog_number", catalog_number, self.get_provider_name())

            # Barcode
            barcode = release.get("barcode")
            if barcode and barcode != "none" and metadata.barcode.status != FieldStatus.FOUND:
                metadata.update_field("barcode", barcode, self.get_provider_name())

        # Track number
        medium_list = recording.get("medium-list", [])
        if medium_list:
            medium = medium_list[0]
            track_list = medium.get("track-list", [])
            if track_list:
                track = track_list[0]
                track_number = track.get("number")
                if track_number and metadata.track_number.status != FieldStatus.FOUND:
                    metadata.update_field("track_number", int(track_number), self.get_provider_name())

    def _fetch_track_details(self, metadata: TrackMetadata, client) -> None:
        """Fetch detailed track information using MusicBrainz ID."""
        try:
            mbid = metadata.musicbrainz_track_id.value
            if not mbid:
                return

            # Fetch recording with includes
            result = client.get_recording_by_id(
                mbid, includes=["artist-credits", "releases", "release-groups", "tags", "isrcs", "work-rels"]
            )

            if result and "recording" in result:
                recording = result["recording"]

                # ISRCs
                isrc_list = recording.get("isrc-list", [])
                if isrc_list and metadata.isrc.status != FieldStatus.FOUND:
                    metadata.update_field("isrc", isrc_list[0], self.get_provider_name())

                # Tags (genres)
                tags = recording.get("tag-list", [])
                if tags:
                    genres = [tag.get("name") for tag in tags if tag.get("name")]
                    if genres and metadata.genre.status != FieldStatus.FOUND:
                        metadata.update_field("genre", genres, self.get_provider_name())

                # Work relations (for composer/lyricist)
                work_relations = recording.get("work-relation-list", [])
                for rel in work_relations:
                    work = rel.get("work", {})
                    work_type = rel.get("type", "")

                    if work_type == "composer":
                        composers = work.get("artist-credit", [])
                        if composers and metadata.composer.status != FieldStatus.FOUND:
                            artist_names = [c.get("artist", {}).get("name", "") for c in composers if c.get("artist")]
                            metadata.update_field("composer", artist_names, self.get_provider_name())

                    elif work_type == "lyricist":
                        lyricists = work.get("artist-credit", [])
                        if lyricists and metadata.lyricist.status != FieldStatus.FOUND:
                            artist_names = [c.get("artist", {}).get("name", "") for c in lyricists if c.get("artist")]
                            metadata.update_field("lyricist", artist_names, self.get_provider_name())

        except Exception as e:
            self._log(f"Error fetching MusicBrainz track details: {e}", "warning")
