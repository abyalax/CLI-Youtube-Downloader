"""
Metadata embedding module using Mutagen.

Embeds enriched metadata, lyrics, and cover art into audio files.
"""

from __future__ import annotations

from pathlib import Path

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata


class MetadataEmbedder:
    """Embeds metadata into audio files using Mutagen."""

    def __init__(self, log_callback=None):
        """
        Initialize metadata embedder.

        Args:
            log_callback: Optional callback for logging
        """
        self.log_callback = log_callback

    def _log(self, message: str, level: str = "info") -> None:
        """Log message if callback is available."""
        if self.log_callback:
            self.log_callback(message, level)

    def embed_metadata(
        self, audio_file: Path, metadata: TrackMetadata, lyrics: str | None = None, cover_art_path: Path | None = None
    ) -> bool:
        """
        Embed metadata into audio file.

        Args:
            audio_file: Path to audio file
            metadata: TrackMetadata object with enriched metadata
            lyrics: Optional lyrics text to embed
            cover_art_path: Optional path to cover art image

        Returns:
            True if successful, False otherwise
        """
        if not audio_file.exists():
            self._log(f"Audio file not found: {audio_file}", "error")
            return False

        try:
            # Determine file type and use appropriate mutagen handler
            ext = audio_file.suffix.lower()

            if ext == ".mp3":
                return self._embed_mp3(audio_file, metadata, lyrics, cover_art_path)
            elif ext in [".m4a", ".mp4", ".m4b"]:
                return self._embed_m4a(audio_file, metadata, lyrics, cover_art_path)
            elif ext in [".flac", ".ogg", ".opus"]:
                return self._embed_flac_ogg(audio_file, metadata, lyrics, cover_art_path)
            else:
                self._log(f"Unsupported audio format for embedding: {ext}", "warning")
                return False

        except Exception as e:
            self._log(f"Error embedding metadata: {e}", "error")
            return False

    def _embed_mp3(
        self, audio_file: Path, metadata: TrackMetadata, lyrics: str | None = None, cover_art_path: Path | None = None
    ) -> bool:
        """Embed metadata into MP3 file using ID3 tags."""
        try:
            from mutagen.id3 import (
                ID3,
                TALB,
                TCOM,
                TCON,
                TDRC,
                TEXT,
                TIT2,
                TPE1,
                TPE2,
                TPOS,
                TRCK,
                TSRC,
                USLT,
                ID3NoHeaderError,
            )
            from mutagen.mp3 import MP3

            # Load audio file
            audio = MP3(str(audio_file))

            # Add ID3 tag if not present
            try:
                audio.add_tags()
            except (ID3NoHeaderError, ValueError):
                # Tags already exist
                pass

            tags = audio.tags

            # Basic metadata
            if metadata.title.status == FieldStatus.FOUND:
                tags["TIT2"] = TIT2(encoding=3, text=metadata.title.value)

            if metadata.artist.status == FieldStatus.FOUND:
                tags["TPE1"] = TPE1(encoding=3, text=metadata.artist.value)

            if metadata.album.status == FieldStatus.FOUND:
                tags["TALB"] = TALB(encoding=3, text=metadata.album.value)

            if metadata.album_artist.status == FieldStatus.FOUND:
                tags["TPE2"] = TPE2(encoding=3, text=metadata.album_artist.value)

            if metadata.year.status == FieldStatus.FOUND or metadata.release_year.status == FieldStatus.FOUND:
                year = metadata.year.value if metadata.year.status == FieldStatus.FOUND else metadata.release_year.value
                tags["TDRC"] = TDRC(encoding=3, text=str(year))

            if metadata.genre.status == FieldStatus.FOUND:
                genres = metadata.genre.value if isinstance(metadata.genre.value, list) else [metadata.genre.value]
                tags["TCON"] = TCON(encoding=3, text="/".join(genres))

            if metadata.track_number.status == FieldStatus.FOUND:
                track_num = metadata.track_number.value
                total_tracks = (
                    metadata.total_tracks.value if metadata.total_tracks.status == FieldStatus.FOUND else None
                )
                if total_tracks:
                    tags["TRCK"] = TRCK(encoding=3, text=f"{track_num}/{total_tracks}")
                else:
                    tags["TRCK"] = TRCK(encoding=3, text=str(track_num))

            if metadata.disc_number.status == FieldStatus.FOUND:
                disc_num = metadata.disc_number.value
                total_discs = metadata.total_discs.value if metadata.total_discs.status == FieldStatus.FOUND else None
                if total_discs:
                    tags["TPOS"] = TPOS(encoding=3, text=f"{disc_num}/{total_discs}")
                else:
                    tags["TPOS"] = TPOS(encoding=3, text=str(disc_num))

            # Credits
            if metadata.composer.status == FieldStatus.FOUND:
                composers = (
                    metadata.composer.value if isinstance(metadata.composer.value, list) else [metadata.composer.value]
                )
                tags["TCOM"] = TCOM(encoding=3, text="/".join(composers))

            if metadata.lyricist.status == FieldStatus.FOUND:
                lyricists = (
                    metadata.lyricist.value if isinstance(metadata.lyricist.value, list) else [metadata.lyricist.value]
                )
                tags["TEXT"] = TEXT(encoding=3, text="/".join(lyricists))

            # Comments/description
            if metadata.description.status == FieldStatus.FOUND:
                from mutagen.id3 import COMM

                tags["COMM"] = COMM(encoding=3, lang="eng", desc="", text=metadata.description.value)

            # Lyrics
            if lyrics:
                tags["USLT::eng"] = USLT(encoding=3, lang="eng", desc="", text=lyrics)

            # Cover art
            if cover_art_path and cover_art_path.exists():
                self._embed_cover_mp3(tags, cover_art_path)

            # ISRC
            if metadata.isrc.status == FieldStatus.FOUND:
                tags["TSRC"] = TSRC(encoding=3, text=metadata.isrc.value)

            # Save
            audio.save()
            self._log(f"Metadata embedded into MP3: {audio_file.name}")
            return True

        except ImportError:
            self._log("mutagen library not available for MP3 embedding", "warning")
            return False
        except Exception as e:
            self._log(f"Error embedding MP3 metadata: {e}", "error")
            return False

    def _embed_m4a(
        self, audio_file: Path, metadata: TrackMetadata, lyrics: str | None = None, cover_art_path: Path | None = None
    ) -> bool:
        """Embed metadata into M4A/MP4 file using MP4 tags."""
        try:
            from mutagen.mp4 import MP4

            # Load audio file
            audio = MP4(str(audio_file))

            # Basic metadata
            if metadata.title.status == FieldStatus.FOUND:
                audio["\xa9nam"] = [metadata.title.value]

            if metadata.artist.status == FieldStatus.FOUND:
                audio["\xa9ART"] = [metadata.artist.value]

            if metadata.album.status == FieldStatus.FOUND:
                audio["\xa9alb"] = [metadata.album.value]

            if metadata.album_artist.status == FieldStatus.FOUND:
                audio["aART"] = [metadata.album_artist.value]

            if metadata.year.status == FieldStatus.FOUND or metadata.release_year.status == FieldStatus.FOUND:
                year = metadata.year.value if metadata.year.status == FieldStatus.FOUND else metadata.release_year.value
                audio["\xa9day"] = [str(year)]

            if metadata.genre.status == FieldStatus.FOUND:
                genres = metadata.genre.value if isinstance(metadata.genre.value, list) else [metadata.genre.value]
                audio["\xa9gen"] = genres

            if metadata.track_number.status == FieldStatus.FOUND:
                track_num = metadata.track_number.value
                total_tracks = (
                    metadata.total_tracks.value if metadata.total_tracks.status == FieldStatus.FOUND else None
                )
                if total_tracks:
                    audio["trkn"] = [(track_num, total_tracks)]
                else:
                    audio["trkn"] = [(track_num, 0)]

            if metadata.disc_number.status == FieldStatus.FOUND:
                disc_num = metadata.disc_number.value
                total_discs = metadata.total_discs.value if metadata.total_discs.status == FieldStatus.FOUND else None
                if total_discs:
                    audio["disk"] = [(disc_num, total_discs)]
                else:
                    audio["disk"] = [(disc_num, 0)]

            # Credits
            if metadata.composer.status == FieldStatus.FOUND:
                composers = (
                    metadata.composer.value if isinstance(metadata.composer.value, list) else [metadata.composer.value]
                )
                audio["\xa9wrt"] = composers

            # Comments/description
            if metadata.description.status == FieldStatus.FOUND:
                audio["\xa9cmt"] = [metadata.description.value]

            # Lyrics
            if lyrics:
                audio["\xa9lyr"] = [lyrics]

            # Cover art
            if cover_art_path and cover_art_path.exists():
                self._embed_cover_m4a(audio, cover_art_path)

            # Save
            audio.save()
            self._log(f"Metadata embedded into M4A: {audio_file.name}")
            return True

        except ImportError:
            self._log("mutagen library not available for M4A embedding", "warning")
            return False
        except Exception as e:
            self._log(f"Error embedding M4A metadata: {e}", "error")
            return False

    def _embed_flac_ogg(
        self, audio_file: Path, metadata: TrackMetadata, lyrics: str | None = None, cover_art_path: Path | None = None
    ) -> bool:
        """Embed metadata into FLAC/OGG file using Vorbis comments."""
        try:
            from mutagen.flac import FLAC
            from mutagen.oggvorbis import OggVorbis

            # Load audio file based on extension
            if audio_file.suffix.lower() == ".flac":
                audio = FLAC(str(audio_file))
            else:
                audio = OggVorbis(str(audio_file))

            # Basic metadata
            if metadata.title.status == FieldStatus.FOUND:
                audio["TITLE"] = metadata.title.value

            if metadata.artist.status == FieldStatus.FOUND:
                audio["ARTIST"] = metadata.artist.value

            if metadata.album.status == FieldStatus.FOUND:
                audio["ALBUM"] = metadata.album.value

            if metadata.album_artist.status == FieldStatus.FOUND:
                audio["ALBUMARTIST"] = metadata.album_artist.value

            if metadata.year.status == FieldStatus.FOUND or metadata.release_year.status == FieldStatus.FOUND:
                year = metadata.year.value if metadata.year.status == FieldStatus.FOUND else metadata.release_year.value
                audio["DATE"] = str(year)

            if metadata.genre.status == FieldStatus.FOUND:
                genres = metadata.genre.value if isinstance(metadata.genre.value, list) else [metadata.genre.value]
                audio["GENRE"] = genres if isinstance(genres, list) else [genres]

            if metadata.track_number.status == FieldStatus.FOUND:
                track_num = metadata.track_number.value
                total_tracks = (
                    metadata.total_tracks.value if metadata.total_tracks.status == FieldStatus.FOUND else None
                )
                if total_tracks:
                    audio["TRACKNUMBER"] = f"{track_num}/{total_tracks}"
                else:
                    audio["TRACKNUMBER"] = str(track_num)

            if metadata.disc_number.status == FieldStatus.FOUND:
                disc_num = metadata.disc_number.value
                total_discs = metadata.total_discs.value if metadata.total_discs.status == FieldStatus.FOUND else None
                if total_discs:
                    audio["DISCNUMBER"] = f"{disc_num}/{total_discs}"
                else:
                    audio["DISCNUMBER"] = str(disc_num)

            # Credits
            if metadata.composer.status == FieldStatus.FOUND:
                composers = (
                    metadata.composer.value if isinstance(metadata.composer.value, list) else [metadata.composer.value]
                )
                audio["COMPOSER"] = composers if isinstance(composers, list) else [composers]

            if metadata.lyricist.status == FieldStatus.FOUND:
                lyricists = (
                    metadata.lyricist.value if isinstance(metadata.lyricist.value, list) else [metadata.lyricist.value]
                )
                audio["LYRICIST"] = lyricists if isinstance(lyricists, list) else [lyricists]

            # Comments/description
            if metadata.description.status == FieldStatus.FOUND:
                audio["DESCRIPTION"] = metadata.description.value
                audio["COMMENT"] = metadata.description.value

            # Lyrics
            if lyrics:
                audio["LYRICS"] = lyrics

            # Cover art (FLAC only)
            if cover_art_path and cover_art_path.exists() and audio_file.suffix.lower() == ".flac":
                self._embed_cover_flac(audio, cover_art_path)

            # Save
            audio.save()
            self._log(f"Metadata embedded into {audio_file.suffix.upper()}: {audio_file.name}")
            return True

        except ImportError:
            self._log("mutagen library not available for FLAC/OGG embedding", "warning")
            return False
        except Exception as e:
            self._log(f"Error embedding FLAC/OGG metadata: {e}", "error")
            return False

    def _embed_cover_mp3(self, tags, cover_art_path: Path) -> None:
        """Embed cover art into MP3 file."""
        try:
            from mutagen.id3 import APIC

            with open(cover_art_path, "rb") as f:
                cover_data = f.read()

            # Determine MIME type
            mime_type = "image/jpeg" if cover_art_path.suffix.lower() in [".jpg", ".jpeg"] else "image/png"

            # Add cover art
            tags["APIC"] = APIC(
                encoding=3,
                mime=mime_type,
                type=3,  # Cover front
                desc="Cover",
                data=cover_data,
            )

            self._log("Cover art embedded into MP3")

        except Exception as e:
            self._log(f"Error embedding MP3 cover art: {e}", "warning")

    def _embed_cover_m4a(self, audio, cover_art_path: Path) -> None:
        """Embed cover art into M4A file."""
        try:
            with open(cover_art_path, "rb") as f:
                cover_data = f.read()

            # Add cover art
            audio["covr"] = [cover_data]

            self._log("Cover art embedded into M4A")

        except Exception as e:
            self._log(f"Error embedding M4A cover art: {e}", "warning")

    def _embed_cover_flac(self, audio, cover_art_path: Path) -> None:
        """Embed cover art into FLAC file."""
        try:
            from mutagen.flac import Picture

            with open(cover_art_path, "rb") as f:
                cover_data = f.read()

            # Determine MIME type
            mime_type = "image/jpeg" if cover_art_path.suffix.lower() in [".jpg", ".jpeg"] else "image/png"

            # Create picture
            picture = Picture()
            picture.type = 3  # Cover front
            picture.mime = mime_type
            picture.data = cover_data

            # Add picture
            audio.add_picture(picture)

            self._log("Cover art embedded into FLAC")

        except Exception as e:
            self._log(f"Error embedding FLAC cover art: {e}", "warning")
