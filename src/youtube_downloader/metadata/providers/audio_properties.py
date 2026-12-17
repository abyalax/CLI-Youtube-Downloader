"""
Technical audio properties extractor.

Extracts technical audio properties like codec, bitrate,
sample rate, channels, BPM, key, and loudness from audio files.
"""

from __future__ import annotations

from pathlib import Path

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class AudioPropertiesProvider(MetadataProvider):
    """Extract technical audio properties from audio files."""

    def get_provider_name(self) -> str:
        return "audio_properties"

    def extract_metadata(self, url: str, metadata: TrackMetadata, audio_file: Path | None = None) -> TrackMetadata:
        """
        Extract technical audio properties from file.

        Args:
            url: YouTube URL (not used)
            metadata: Existing TrackMetadata object to enrich
            audio_file: Path to audio file (required)

        Returns:
            Enriched TrackMetadata object
        """
        if not audio_file or not audio_file.exists():
            self._log("Audio file not provided for properties extraction", "warning")
            return metadata

        self._log(f"Extracting audio properties from: {audio_file.name}")

        try:
            # Try using ffprobe (part of FFmpeg)
            self._extract_with_ffprobe(audio_file, metadata)

            # Try using mutagen for additional metadata
            self._extract_with_mutagen(audio_file, metadata)

            # Try using librosa for BPM and key detection
            self._extract_with_librosa(audio_file, metadata)

            self._log("Audio properties extraction complete")

        except Exception as e:
            self._log(f"Error extracting audio properties: {e}", "error")

        return metadata

    def _extract_with_ffprobe(self, audio_file: Path, metadata: TrackMetadata) -> None:
        """Extract properties using ffprobe."""
        try:
            import json
            import subprocess

            # Run ffprobe to get JSON output
            cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(audio_file)]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=self.timeout)

            if result.returncode == 0:
                data = json.loads(result.stdout)

                # Extract format info
                format_info = data.get("format", {})
                duration = format_info.get("duration")
                if duration and metadata.duration.status != FieldStatus.FOUND:
                    metadata.update_field("duration", float(duration), self.get_provider_name())

                # Extract stream info
                streams = data.get("streams", [])
                for stream in streams:
                    if stream.get("codec_type") == "audio":
                        # Codec
                        codec = stream.get("codec_name")
                        if codec and metadata.codec.status != FieldStatus.FOUND:
                            metadata.update_field("codec", codec, self.get_provider_name())

                        # Bitrate
                        bitrate = stream.get("bit_rate")
                        if bitrate and metadata.bitrate.status != FieldStatus.FOUND:
                            metadata.update_field("bitrate", int(bitrate), self.get_provider_name())

                        # Sample rate
                        sample_rate = stream.get("sample_rate")
                        if sample_rate and metadata.sample_rate.status != FieldStatus.FOUND:
                            metadata.update_field("sample_rate", int(sample_rate), self.get_provider_name())

                        # Channels
                        channels = stream.get("channels")
                        if channels and metadata.channels.status != FieldStatus.FOUND:
                            metadata.update_field("channels", channels, self.get_provider_name())

                        break

        except Exception as e:
            self._log(f"ffprobe extraction failed: {e}", "warning")

    def _extract_with_mutagen(self, audio_file: Path, metadata: TrackMetadata) -> None:
        """Extract properties using mutagen library."""
        try:
            from mutagen import File
            from mutagen.id3 import ID3

            audio = File(str(audio_file))

            if audio is None:
                return

            # Get format-specific info
            if hasattr(audio, "info"):
                info = audio.info

                # Bitrate
                if hasattr(info, "bitrate") and info.bitrate and metadata.bitrate.status != FieldStatus.FOUND:
                    metadata.update_field("bitrate", info.bitrate, self.get_provider_name())

                # Sample rate
                if (
                    hasattr(info, "sample_rate")
                    and info.sample_rate
                    and metadata.sample_rate.status != FieldStatus.FOUND
                ):
                    metadata.update_field("sample_rate", info.sample_rate, self.get_provider_name())

                # Channels
                if hasattr(info, "channels") and info.channels and metadata.channels.status != FieldStatus.FOUND:
                    metadata.update_field("channels", info.channels, self.get_provider_name())

                # Length (duration)
                if hasattr(info, "length") and info.length and metadata.duration.status != FieldStatus.FOUND:
                    metadata.update_field("duration", info.length, self.get_provider_name())

            # Extract embedded metadata (ID3 tags, etc.)
            if audio.tags:
                tags = audio.tags

                # ReplayGain
                if "TXXX:replaygain_track_gain" in tags:
                    replaygain = tags["TXXX:replaygain_track_gain"]
                    if replaygain and metadata.replaygain_track_gain.status != FieldStatus.FOUND:
                        metadata.update_field("replaygain_track_gain", str(replaygain), self.get_provider_name())

                if "TXXX:replaygain_album_gain" in tags:
                    replaygain = tags["TXXX:replaygain_album_gain"]
                    if replaygain and metadata.replaygain_album_gain.status != FieldStatus.FOUND:
                        metadata.update_field("replaygain_album_gain", str(replaygain), self.get_provider_name())

        except ImportError:
            self._log("mutagen library not available", "warning")
        except Exception as e:
            self._log(f"mutagen extraction failed: {e}", "warning")

    def _extract_with_librosa(self, audio_file: Path, metadata: TrackMetadata) -> None:
        """Extract BPM and key using librosa."""
        try:
            import librosa
            import numpy as np

            # Load audio
            y, sr = librosa.load(str(audio_file), sr=None)

            # Detect BPM
            tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
            if tempo and metadata.bpm.status != FieldStatus.FOUND:
                metadata.update_field("bpm", round(tempo, 2), self.get_provider_name())

            # Detect key (chroma)
            chroma = librosa.feature.chroma_cqt(y=y, sr=sr)
            chroma_mean = np.mean(chroma, axis=1)

            # Find the key with maximum energy
            key_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
            key_index = np.argmax(chroma_mean)
            key_name = key_names[key_index]

            # Determine major/minor by comparing third intervals
            # Simplified approach
            metadata.update_field("musical_key", key_name, self.get_provider_name())

            # Loudness (RMS)
            rms = librosa.feature.rms(y=y)
            loudness_db = np.mean(librosa.amplitude_to_db(rms))
            if metadata.loudness.status != FieldStatus.FOUND:
                metadata.update_field("loudness", round(loudness_db, 2), self.get_provider_name())

        except ImportError:
            self._log("librosa library not available (optional for BPM/key detection)", "info")
        except Exception as e:
            self._log(f"librosa extraction failed: {e}", "warning")
