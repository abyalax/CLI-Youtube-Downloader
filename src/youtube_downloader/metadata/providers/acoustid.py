"""
AcoustID metadata provider.

Uses AcoustID audio fingerprinting to identify tracks
and retrieve metadata from MusicBrainz.

Note: Requires an audio file for fingerprinting.
"""

from __future__ import annotations

import time
from pathlib import Path

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class AcoustIDProvider(MetadataProvider):
    """Extract metadata using AcoustID audio fingerprinting."""

    def __init__(self, timeout: int = 10, log_callback=None, api_key: str | None = None):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 0.5
        self._api_key = api_key or "ACOUSTID_API_KEY_REQUIRED"  # User must provide
        self._base_url = "https://api.acoustid.org/v2/lookup"

    def get_provider_name(self) -> str:
        return "acoustid"

    def extract_metadata(self, url: str, metadata: TrackMetadata, audio_file: Path | None = None) -> TrackMetadata:
        """
        Extract metadata using AcoustID fingerprinting.

        Args:
            url: YouTube URL (not used directly)
            metadata: Existing TrackMetadata object to enrich
            audio_file: Path to audio file for fingerprinting (required)

        Returns:
            Enriched TrackMetadata object
        """
        if not audio_file or not audio_file.exists():
            self._log("Audio file not provided for AcoustID fingerprinting", "warning")
            return metadata

        if self._api_key == "ACOUSTID_API_KEY_REQUIRED":
            self._log("AcoustID API key not provided, skipping", "warning")
            return metadata

        self._log("Generating AcoustID fingerprint")

        try:
            # Generate fingerprint
            fingerprint = self._generate_fingerprint(audio_file)
            if not fingerprint:
                self._log("Failed to generate audio fingerprint", "warning")
                return metadata

            # Query AcoustID
            self._log("Querying AcoustID API")
            self._query_acoustid(fingerprint, metadata)
            time.sleep(self._rate_limit_delay)

            self._log("AcoustID metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting AcoustID metadata: {e}", "error")

        return metadata

    def _generate_fingerprint(self, audio_file: Path) -> str | None:
        """Generate Chromaprint fingerprint from audio file."""
        try:
            # Try using chromaprint library
            try:
                import chromaprint

                # Decode audio and generate fingerprint
                fp, _duration = chromaprint.fingerprint_file(str(audio_file))
                return fp
            except ImportError:
                self._log("chromaprint library not available", "warning")

            # Fallback: try using fpcalc command-line tool
            import subprocess

            result = subprocess.run(
                ["fpcalc", "-json", str(audio_file)], capture_output=True, text=True, timeout=self.timeout
            )

            if result.returncode == 0:
                import json

                data = json.loads(result.stdout)
                return data.get("fingerprint")

        except Exception as e:
            self._log(f"Error generating fingerprint: {e}", "warning")

        return None

    def _query_acoustid(self, fingerprint: str, metadata: TrackMetadata) -> None:
        """Query AcoustID API with fingerprint."""
        try:
            import urllib.parse
            import urllib.request

            params = {
                "format": "json",
                "client": self._api_key,
                "fingerprint": fingerprint,
                "meta": "recordingnames+releasegroups+releaseids+artistnames+tracks",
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

                    if result and "results" in result:
                        results = result["results"]
                        if results:
                            # Use the best match (highest score)
                            best_result = max(results, key=lambda x: x.get("score", 0))
                            self._process_result(best_result, metadata)

        except Exception as e:
            self._log(f"AcoustID query failed: {e}", "warning")

    def _process_result(self, result: dict, metadata: TrackMetadata) -> None:
        """Process AcoustID result."""
        # AcoustID ID
        acoustid_id = result.get("id")
        if acoustid_id:
            metadata.update_field("acoustid_id", acoustid_id, self.get_provider_name())

        # Recording info
        recordings = result.get("recordings", [])
        if recordings:
            # Use the first recording
            recording = recordings[0]

            # Title
            title = recording.get("name")
            if title and metadata.title.status != FieldStatus.FOUND:
                metadata.update_field("title", title, self.get_provider_name())

            # Artists
            artists = recording.get("artists", [])
            if artists and metadata.artist.status != FieldStatus.FOUND:
                artist_names = [a.get("name", "") for a in artists]
                metadata.update_field("artist", ", ".join(artist_names), self.get_provider_name())

            # Release groups (albums)
            release_groups = recording.get("releasegroups", [])
            if release_groups and metadata.album.status != FieldStatus.FOUND:
                album = release_groups[0].get("name")
                if album:
                    metadata.update_field("album", album, self.get_provider_name())

            # Duration
            duration = recording.get("duration")
            if duration and metadata.duration.status != FieldStatus.FOUND:
                metadata.update_field("duration", duration, self.get_provider_name())
