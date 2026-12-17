"""
Discogs metadata provider.

Uses the Discogs API to enrich metadata with release information,
cover art, and detailed credits.
"""

from __future__ import annotations

import time

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class DiscogsProvider(MetadataProvider):
    """Extract metadata from Discogs."""

    def __init__(self, timeout: int = 10, log_callback=None):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 1.0  # Discogs requires rate limiting
        self._client = None

    def get_provider_name(self) -> str:
        return "discogs"

    def _get_client(self):
        """Get or create Discogs client."""
        if self._client is None:
            try:
                import discogs_client

                # Create client without authentication (read-only, rate limited)
                self._client = discogs_client.Client("YouTubeDownloader/1.0", user_token=None)
            except ImportError:
                self._log("discogs_client library not available", "warning")
                return None
        return self._client

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from Discogs.

        Args:
            url: YouTube URL (not used directly, we use existing metadata)
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log("Searching Discogs for metadata")

        client = self._get_client()
        if not client:
            return metadata

        try:
            # Get basic info from existing metadata
            title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
            artist = metadata.artist.value if metadata.artist.status == FieldStatus.FOUND else None
            album = metadata.album.value if metadata.album.status == FieldStatus.FOUND else None

            # Try to find by artist and title
            if artist and title:
                self._log(f"Searching Discogs by artist/title: {artist} - {title}")
                self._search_by_artist_title(artist, title, album, metadata, client)
                time.sleep(self._rate_limit_delay)

            self._log("Discogs metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting Discogs metadata: {e}", "error")

        return metadata

    def _search_by_artist_title(
        self, artist: str, title: str, album: str | None, metadata: TrackMetadata, client
    ) -> None:
        """Search Discogs by artist and title."""
        try:
            # Search for tracks
            query = f"{artist} {title}"
            results = client.search(query, type="release")

            if results:
                # Try to find the best match
                best_match = self._find_best_match(results, artist, title, album)

                if best_match:
                    self._process_release(best_match, metadata)

        except Exception as e:
            self._log(f"Discogs search failed: {e}", "warning")

    def _find_best_match(self, results, artist: str, title: str, album: str | None):
        """Find the best matching release from search results."""

        for result in results:
            # Skip non-release results
            if result.type != "release":
                continue

            result_data = result.data

            # Check artist match
            result_artists = result_data.get("artists", [])
            result_artist_names = [a.get("name", "") for a in result_artists]

            artist_match = any(artist.lower() in ra.lower() for ra in result_artist_names)

            # Check title match
            result_title = result_data.get("title", "")
            title_match = title.lower() in result_title.lower()

            # Check album match if provided
            album_match = True
            if album:
                album_match = album.lower() in result_title.lower()

            if artist_match and title_match and album_match:
                return result

        # Return first release if no perfect match
        for result in results:
            if result.type == "release":
                return result

        return None

    def _process_release(self, release, metadata: TrackMetadata) -> None:
        """Process a Discogs release object."""
        try:
            # Get full release details
            release_data = release.data

            # Discogs ID
            discogs_id = release_data.get("id")
            if discogs_id:
                metadata.update_field("discogs_track_id", discogs_id, self.get_provider_name())

            # Master ID
            master_id = release_data.get("master_id")
            if master_id:
                metadata.update_field("discogs_master_id", master_id, self.get_provider_name())

            # Album title
            album = release_data.get("title")
            if album and metadata.album.status != FieldStatus.FOUND:
                metadata.update_field("album", album, self.get_provider_name())

            # Artists
            artists = release_data.get("artists", [])
            if artists and metadata.artist.status != FieldStatus.FOUND:
                artist_names = [a.get("name", "") for a in artists]
                metadata.update_field("artist", ", ".join(artist_names), self.get_provider_name())

            # Release date
            released = release_data.get("released")
            if released and metadata.release_date.status != FieldStatus.FOUND:
                metadata.update_field("release_date", released, self.get_provider_name())
                # Extract year
                import re

                year_match = re.match(r"(\d{4})", released)
                if year_match:
                    metadata.update_field("release_year", int(year_match.group(1)), self.get_provider_name())

            # Label
            labels = release_data.get("labels", [])
            if labels and metadata.record_label.status != FieldStatus.FOUND:
                label_names = [label.get("name", "") for label in labels]
                metadata.update_field("record_label", label_names[0] if label_names else None, self.get_provider_name())

            # Catalog number
            if labels:
                catalog_numbers = [label.get("catalog_number", "") for label in labels if label.get("catalog_number")]
                if catalog_numbers and metadata.catalog_number.status != FieldStatus.FOUND:
                    metadata.update_field("catalog_number", catalog_numbers[0], self.get_provider_name())

            # Genre/Style
            genres = release_data.get("genres", [])
            if genres and metadata.genre.status != FieldStatus.FOUND:
                metadata.update_field("genre", genres, self.get_provider_name())

            styles = release_data.get("styles", [])
            if styles and metadata.style.status != FieldStatus.FOUND:
                metadata.update_field("style", styles, self.get_provider_name())

            # Tracklist
            tracklist = release_data.get("tracklist", [])
            if tracklist:
                # Try to find matching track
                title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
                if title:
                    for track in tracklist:
                        track_title = track.get("title", "")
                        if title.lower() in track_title.lower():
                            # Track number
                            position = track.get("position")
                            if position and metadata.track_number.status != FieldStatus.FOUND:
                                # Extract numeric position
                                import re

                                num_match = re.search(r"\d+", position)
                                if num_match:
                                    metadata.update_field(
                                        "track_number", int(num_match.group()), self.get_provider_name()
                                    )

                            # Duration
                            duration = track.get("duration")
                            if duration and metadata.duration.status != FieldStatus.FOUND:
                                # Parse duration (e.g., "4:32")
                                minutes, seconds = duration.split(":")
                                total_seconds = int(minutes) * 60 + int(seconds)
                                metadata.update_field("duration", total_seconds, self.get_provider_name())
                            break

            # Additional images (better quality cover art)
            images = release_data.get("images", [])
            if images and metadata.cover_art_url.status != FieldStatus.FOUND:
                # Get the highest resolution image
                best_image = max(images, key=lambda x: x.get("width", 0) * x.get("height", 0), default=None)
                if best_image:
                    image_url = best_image.get("uri")
                    if image_url:
                        metadata.update_field("cover_art_url", image_url, self.get_provider_name())
                        metadata.update_field("cover_art_source", "discogs", self.get_provider_name())

        except Exception as e:
            self._log(f"Error processing Discogs release: {e}", "warning")
