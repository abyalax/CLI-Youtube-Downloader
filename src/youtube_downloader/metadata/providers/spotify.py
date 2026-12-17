"""
Spotify metadata provider.

Uses the Spotify Web API to enrich metadata with track information,
audio features (BPM, key, loudness), and album details.

Note: Requires Spotify API credentials for full functionality.
Can work in limited mode without credentials.
"""

from __future__ import annotations

import time

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class SpotifyProvider(MetadataProvider):
    """Extract metadata from Spotify."""

    def __init__(
        self, timeout: int = 10, log_callback=None, client_id: str | None = None, client_secret: str | None = None
    ):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 0.5
        self._client_id = client_id
        self._client_secret = client_secret
        self._token = None
        self._sp = None

    def get_provider_name(self) -> str:
        return "spotify"

    def _get_client(self):
        """Get or create Spotify client."""
        if self._sp is None:
            try:
                import spotipy
                from spotipy.oauth2 import SpotifyClientCredentials

                if self._client_id and self._client_secret:
                    # Use provided credentials
                    auth_manager = SpotifyClientCredentials(
                        client_id=self._client_id, client_secret=self._client_secret
                    )
                    self._sp = spotipy.Spotify(auth_manager=auth_manager)
                else:
                    # Try without credentials (limited functionality)
                    self._log("Spotify credentials not provided, using limited mode", "warning")
                    self._sp = None
            except ImportError:
                self._log("spotipy library not available", "warning")
                return None
        return self._sp

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from Spotify.

        Args:
            url: YouTube URL (not used directly, we use existing metadata)
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log("Searching Spotify for metadata")

        sp = self._get_client()
        if not sp:
            return metadata

        try:
            # Get basic info from existing metadata
            title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
            artist = metadata.artist.value if metadata.artist.status == FieldStatus.FOUND else None
            album = metadata.album.value if metadata.album.status == FieldStatus.FOUND else None

            # Try to find by artist and title
            if artist and title:
                self._log(f"Searching Spotify by artist/title: {artist} - {title}")
                self._search_by_artist_title(artist, title, album, metadata, sp)
                time.sleep(self._rate_limit_delay)

            # If we have Spotify track ID, fetch audio features
            if metadata.spotify_id.status == FieldStatus.FOUND:
                self._fetch_audio_features(metadata, sp)

            self._log("Spotify metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting Spotify metadata: {e}", "error")

        return metadata

    def _search_by_artist_title(self, artist: str, title: str, album: str | None, metadata: TrackMetadata, sp) -> None:
        """Search Spotify by artist and title."""
        try:
            query = f"track:{title} artist:{artist}"
            if album:
                query += f" album:{album}"

            results = sp.search(q=query, type="track", limit=5)

            if results and "tracks" in results:
                tracks = results["tracks"]["items"]
                if tracks:
                    # Use the first result
                    self._process_track(tracks[0], metadata)

        except Exception as e:
            self._log(f"Spotify search failed: {e}", "warning")

    def _process_track(self, track: dict, metadata: TrackMetadata) -> None:
        """Process a Spotify track object."""
        # Spotify ID
        spotify_id = track.get("id")
        if spotify_id:
            metadata.update_field("spotify_id", spotify_id, self.get_provider_name())

        # Title
        name = track.get("name")
        if name and metadata.title.status != FieldStatus.FOUND:
            metadata.update_field("title", name, self.get_provider_name())

        # Artists
        artists = track.get("artists", [])
        if artists and metadata.artist.status != FieldStatus.FOUND:
            artist_names = [a.get("name", "") for a in artists]
            metadata.update_field("artist", ", ".join(artist_names), self.get_provider_name())

        # Album
        album_info = track.get("album")
        if album_info:
            album_name = album_info.get("name")
            if album_name and metadata.album.status != FieldStatus.FOUND:
                metadata.update_field("album", album_name, self.get_provider_name())

            # Album ID
            album_id = album_info.get("id")
            if album_id:
                metadata.update_field("spotify_album_id", album_id, self.get_provider_name())

            # Album artists
            album_artists = album_info.get("artists", [])
            if album_artists and metadata.album_artist.status != FieldStatus.FOUND:
                album_artist_names = [a.get("name", "") for a in album_artists]
                metadata.update_field("album_artist", ", ".join(album_artist_names), self.get_provider_name())

            # Release date
            release_date = album_info.get("release_date")
            if release_date and metadata.release_date.status != FieldStatus.FOUND:
                metadata.update_field("release_date", release_date, self.get_provider_name())
                # Extract year
                import re

                year_match = re.match(r"(\d{4})", release_date)
                if year_match:
                    metadata.update_field("release_year", int(year_match.group(1)), self.get_provider_name())

            # Cover art (high quality)
            images = album_info.get("images", [])
            if images and metadata.cover_art_url.status != FieldStatus.FOUND:
                # Get the highest resolution image
                best_image = max(images, key=lambda x: x.get("width", 0) * x.get("height", 0), default=None)
                if best_image:
                    image_url = best_image.get("url")
                    if image_url:
                        metadata.update_field("cover_art_url", image_url, self.get_provider_name())
                        metadata.update_field("cover_art_source", "spotify", self.get_provider_name())

        # Track number
        track_number = track.get("track_number")
        if track_number and metadata.track_number.status != FieldStatus.FOUND:
            metadata.update_field("track_number", track_number, self.get_provider_name())

        # Duration
        duration_ms = track.get("duration_ms")
        if duration_ms and metadata.duration.status != FieldStatus.FOUND:
            metadata.update_field("duration", duration_ms / 1000, self.get_provider_name())

        # Explicit
        explicit = track.get("explicit")
        if explicit is not None and metadata.explicit.status != FieldStatus.FOUND:
            metadata.update_field("explicit", explicit, self.get_provider_name())

        # ISRC
        isrc = track.get("external_ids", {}).get("isrc")
        if isrc and metadata.isrc.status != FieldStatus.FOUND:
            metadata.update_field("isrc", isrc, self.get_provider_name())

    def _fetch_audio_features(self, metadata: TrackMetadata, sp) -> None:
        """Fetch audio features (BPM, key, loudness)."""
        try:
            spotify_id = metadata.spotify_id.value
            if not spotify_id:
                return

            features = sp.audio_features([spotify_id])

            if features and features[0]:
                feature = features[0]

                # BPM (tempo)
                tempo = feature.get("tempo")
                if tempo and metadata.bpm.status != FieldStatus.FOUND:
                    metadata.update_field("bpm", round(tempo, 2), self.get_provider_name())

                # Musical key
                key = feature.get("key")
                if key is not None and metadata.musical_key.status != FieldStatus.FOUND:
                    # Convert Spotify key (0-11) to musical notation
                    key_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
                    key_name = key_names[key]
                    mode = feature.get("mode")  # 0 = minor, 1 = major
                    mode_suffix = " major" if mode == 1 else " minor"
                    metadata.update_field("musical_key", key_name + mode_suffix, self.get_provider_name())

                # Loudness
                loudness = feature.get("loudness")
                if loudness and metadata.loudness.status != FieldStatus.FOUND:
                    metadata.update_field("loudness", round(loudness, 2), self.get_provider_name())

                # Acousticness
                acousticness = feature.get("acousticness")
                if acousticness is not None and metadata.acoustic.status != FieldStatus.FOUND:
                    metadata.update_field("acoustic", acousticness > 0.5, self.get_provider_name())

                # Instrumentalness
                instrumentalness = feature.get("instrumentalness")
                if instrumentalness is not None and metadata.instrumental.status != FieldStatus.FOUND:
                    metadata.update_field("instrumental", instrumentalness > 0.5, self.get_provider_name())

        except Exception as e:
            self._log(f"Error fetching Spotify audio features: {e}", "warning")
