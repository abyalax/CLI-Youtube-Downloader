"""
Last.fm metadata provider.

Uses the Last.fm API to enrich metadata with tags, similar tracks,
and additional track information.
"""

from __future__ import annotations

import time

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class LastFMProvider(MetadataProvider):
    """Extract metadata from Last.fm."""

    def __init__(self, timeout: int = 10, log_callback=None, api_key: str | None = None):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 0.5
        self._api_key = api_key or "LASTFM_API_KEY_REQUIRED"  # User must provide
        self._base_url = "http://ws.audioscrobbler.com/2.0/"

    def get_provider_name(self) -> str:
        return "lastfm"

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from Last.fm.

        Args:
            url: YouTube URL (not used directly, we use existing metadata)
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log("Searching Last.fm for metadata")

        if self._api_key == "LASTFM_API_KEY_REQUIRED":
            self._log("Last.fm API key not provided, skipping", "warning")
            return metadata

        try:
            # Get basic info from existing metadata
            title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
            artist = metadata.artist.value if metadata.artist.status == FieldStatus.FOUND else None

            if artist and title:
                self._log(f"Searching Last.fm by artist/title: {artist} - {title}")
                self._search_by_artist_title(artist, title, metadata)
                time.sleep(self._rate_limit_delay)

            self._log("Last.fm metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting Last.fm metadata: {e}", "error")

        return metadata

    def _search_by_artist_title(self, artist: str, title: str, metadata: TrackMetadata) -> None:
        """Search Last.fm by artist and title."""
        try:
            import urllib.parse
            import urllib.request

            # Search for track info
            params = {
                "method": "track.getInfo",
                "api_key": self._api_key,
                "artist": artist,
                "track": title,
                "format": "json",
            }

            query_string = urllib.parse.urlencode(params)
            url = f"{self._base_url}?{query_string}"

            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    data = response.read().decode("utf-8")
                    import json

                    result = json.loads(data)

                    if result and "track" in result:
                        self._process_track(result["track"], metadata)

        except Exception as e:
            self._log(f"Last.fm search failed: {e}", "warning")

    def _process_track(self, track: dict, metadata: TrackMetadata) -> None:
        """Process a Last.fm track object."""
        # Track name
        name = track.get("name")
        if name and metadata.title.status != FieldStatus.FOUND:
            metadata.update_field("title", name, self.get_provider_name())

        # Artist
        artist_info = track.get("artist")
        if artist_info:
            artist_name = artist_info.get("name") if isinstance(artist_info, dict) else artist_info
            if artist_name and metadata.artist.status != FieldStatus.FOUND:
                metadata.update_field("artist", artist_name, self.get_provider_name())

        # Album
        album_info = track.get("album")
        if album_info:
            album_name = album_info.get("title") if isinstance(album_info, dict) else album_info
            if album_name and metadata.album.status != FieldStatus.FOUND:
                metadata.update_field("album", album_name, self.get_provider_name())

        # Duration
        duration = track.get("duration")
        if duration and metadata.duration.status != FieldStatus.FOUND:
            metadata.update_field("duration", int(duration) / 1000, self.get_provider_name())

        # Tags (genres)
        toptags = track.get("toptags", {})
        tag_list = toptags.get("tag", [])
        if tag_list:
            tags = [tag.get("name", "") for tag in tag_list if tag.get("name")]
            if tags and metadata.genre.status != FieldStatus.FOUND:
                metadata.update_field("genre", tags, self.get_provider_name())

        # Last.fm track ID
        mbid = track.get("mbid")
        if mbid and metadata.lastfm_track_id.status != FieldStatus.FOUND:
            metadata.update_field("lastfm_track_id", mbid, self.get_provider_name())
