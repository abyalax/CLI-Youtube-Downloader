#!/usr/bin/env python3
"""
YouTube Media Bulk Downloader
Downloads audio or video from YouTube videos listed in a .txt file
Features: Resume capability, skip duplicates, organized output folders, audio/video/video-only mode selection
"""

import json
import os
import sys
from datetime import datetime
from pathlib import Path

import yt_dlp

from youtube_downloader.exceptions import (
    CoverArtError,
    DownloadError,
    FFmpegError,
    LyricsRetrievalError,
    VideoExtractionError,
)
from youtube_downloader.logger import YTDLPLogger
from youtube_downloader.metadata import MetadataEmbedder, MetadataEnricher
from youtube_downloader.metadata.cover_art import CoverArtRetriever
from youtube_downloader.metadata.lyrics import LyricsRetriever, save_lrc_file


class YouTubeMediaDownloader:
    def __init__(
        self,
        links_file,
        output_dir="downloads",
        resume=True,
        ffmpeg_path=None,
        single_link=None,
        download_video=False,
        video_only=False,
        lyrics_only=False,
        show_debug=True,
        show_progress=True,
        quiet=False,
        log_callback=None,
        enable_lyrics=True,
        enable_cover=True,
        lyrics_sources=None,
        lyrics_language="en",
        refresh_lyrics=False,
        refresh_cover=False,
        enable_metadata=True,
        metadata_providers=None,
        metadata_api_keys=None,
        save_metadata_json=True,
        embed_metadata=True,
    ):
        """
        Initialize downloader

        Args:
            links_file: Path to .txt file with YouTube links (one per line)
            output_dir: Directory to save downloaded audio files
            resume: Whether to skip already downloaded files
            ffmpeg_path: Custom path to FFmpeg binary
            single_link: Download single link instead of file
            download_video: Download video instead of audio (default: False)
            video_only: Download video only without audio (default: False)
            lyrics_only: Download lyrics only without media (default: False)
            enable_lyrics: Whether to retrieve lyrics (default: True)
            enable_cover: Whether to retrieve cover art (default: True)
            lyrics_sources: List of lyrics source priorities (default: ["lrclib", "youtube", "metadata"])
            lyrics_language: Preferred language for subtitles (default: "en")
            refresh_lyrics: Whether to overwrite existing lyrics files (default: False)
            refresh_cover: Whether to overwrite existing cover images (default: False)
            enable_metadata: Whether to extract and enrich metadata (default: True)
            metadata_providers: List of metadata providers to use (default: all)
            metadata_api_keys: Dictionary of API keys for metadata providers
            save_metadata_json: Whether to save metadata as JSON file (default: False)
            embed_metadata: Whether to embed metadata into audio file (default: True)
        """
        self.links_file = links_file
        self.single_link = single_link
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)

        self.resume = resume
        self.ffmpeg_path = ffmpeg_path
        self.download_video = download_video
        self.video_only = video_only
        self.lyrics_only = lyrics_only
        self.show_debug = show_debug
        self.show_progress = show_progress
        self.quiet = quiet
        self.log_callback = log_callback
        self._last_progress = -1
        self.js_runtimes = {"node": {}}
        self.remote_components = []
        self.youtube_player_clients = ["web", "android", "ios"]

        # Lyrics and cover art settings
        self.enable_lyrics = enable_lyrics
        self.enable_cover = enable_cover
        self.lyrics_sources = lyrics_sources
        self.lyrics_language = lyrics_language
        self.refresh_lyrics = refresh_lyrics
        self.refresh_cover = refresh_cover

        # Metadata settings
        self.enable_metadata = enable_metadata
        self.metadata_providers = metadata_providers
        self.metadata_api_keys = metadata_api_keys
        self.save_metadata_json = save_metadata_json
        self.embed_metadata = embed_metadata

        # Initialize retrievers
        self.lyrics_retriever = LyricsRetriever(
            enable_lyrics=enable_lyrics, sources=lyrics_sources, language=lyrics_language, log_callback=log_callback
        )
        self.cover_retriever = CoverArtRetriever(enable_cover=enable_cover, log_callback=log_callback)

        # Initialize metadata enricher
        self.metadata_enricher = MetadataEnricher(
            timeout=10, log_callback=log_callback, provider_priority=metadata_providers, api_keys=metadata_api_keys
        )

        # Initialize metadata embedder
        self.metadata_embedder = MetadataEmbedder(log_callback=log_callback)

        # Set FFmpeg location if provided
        if ffmpeg_path:
            os.environ["PATH"] = f"{ffmpeg_path};{os.environ.get('PATH', '')}"

        # Keep download history in one user-level location for every output
        # directory and mode. Path.home() keeps this cross-platform.
        self.log_file = Path.home() / ".log" / "download_log.json"
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self.download_log = self._load_log()

    def _load_log(self):
        """Load download log from file (successful and failed)"""
        if self.log_file.exists():
            try:
                with open(self.log_file, encoding="utf-8") as f:
                    log_data = json.load(f)
                    # Ensure structure exists
                    if not isinstance(log_data, dict):
                        return {"successful": {}, "failed": {}}
                    # Migrate old format (flat dict) to new format (with successful/failed keys)
                    if "successful" not in log_data and "failed" not in log_data:
                        # Old format: treat all as successful
                        return {"successful": log_data, "failed": {}}
                    if "successful" not in log_data:
                        log_data["successful"] = {}
                    if "failed" not in log_data:
                        log_data["failed"] = {}
                    return log_data
            except (json.JSONDecodeError, OSError) as e:
                print(f"Error loading log file: {e}")
                return {"successful": {}, "failed": {}}
        return {"successful": {}, "failed": {}}

    def _save_log(self):
        """Save download log to file"""
        try:
            with open(self.log_file, "w", encoding="utf-8") as f:
                json.dump(self.download_log, f, indent=2, ensure_ascii=False)
        except OSError as e:
            print(f"Error saving log file: {e}")

    def _read_links(self):
        """Read YouTube links from .txt file or return single link"""
        # If single link mode, return it directly
        if self.single_link:
            return [self.single_link]

        # Otherwise read from file
        try:
            with open(self.links_file, encoding="utf-8") as f:
                links = [line.strip() for line in f if line.strip()]
            return links
        except FileNotFoundError:
            print(f"File not found: {self.links_file}")
            sys.exit(1)
        except OSError as e:
            print(f"Error reading file: {e}")
            sys.exit(1)

    def _get_safe_filename(self, title, url):
        """Create safe filename from video title"""
        # Remove invalid characters
        invalid_chars = '<>:"/\\|?*'
        safe_title = "".join(c for c in title if c not in invalid_chars)
        safe_title = safe_title.strip()[:100]  # Limit length
        return safe_title if safe_title else url.split("v=")[-1][:11]

    def _determine_audio_path(self, info: dict, title: str) -> Path:
        """Determine the audio file path for metadata extraction."""
        safe_title = self._get_safe_filename(title, info.get("webpage_url", ""))

        if self.lyrics_only:
            # No audio file in lyrics-only mode
            return self.output_dir / safe_title
        elif self.download_video or self.video_only:
            audio_ext = "mp4" if self.download_video else info.get("ext", "mp4")
            audio_filename = f"{safe_title}.{audio_ext}"
            audio_path = self.output_dir / audio_filename
        else:
            audio_ext = "mp3"
            audio_filename = f"{safe_title}.{audio_ext}"
            audio_path = self.output_dir / audio_filename

        # Find the actual file if the guessed path doesn't exist
        if not audio_path.exists():
            for ext in ["mp3", "mp4", "webm", "m4a"]:
                test_path = self.output_dir / f"{safe_title}.{ext}"
                if test_path.exists():
                    return test_path

        return audio_path

    def download(self):
        """Download all videos from links file"""
        links = self._read_links()

        if not links:
            print("WARNING: No links found in file")
            return

        print(f"Found {len(links)} link(s) to process")
        print(f"Output directory: {self.output_dir.resolve()}")
        print(f"Resume mode: {'ON' if self.resume else 'OFF'}")
        if self.lyrics_only:
            print("Download mode: Lyrics Only")
        elif self.video_only:
            print("Download mode: Video Only")
        elif self.download_video:
            print("Download mode: Video")
        else:
            print("Download mode: Audio")
        print("-" * 60)

        successful = 0
        skipped = 0
        failed = 0

        for idx, url in enumerate(links, 1):
            print(f"\n[{idx}/{len(links)}] Processing: {url}")

            # Check if already downloaded
            if self.resume and url in self.download_log["successful"]:
                print(f"Already downloaded: {self.download_log['successful'][url]}")
                skipped += 1
                continue

            try:
                title = self._download_media(url)
                if title:
                    self.download_log["successful"][url] = {"title": title, "downloaded_at": datetime.now().isoformat()}
                    self._save_log()
                    successful += 1
                    print(f"Success: {title}")
                else:
                    failed += 1
            except DownloadError as e:
                import traceback

                error_str = str(e)
                tb_str = traceback.format_exc()

                self.download_log["failed"][url] = {
                    "error": error_str,
                    "traceback": tb_str,
                    "failed_at": datetime.now().isoformat(),
                }
                self._save_log()

                print(f"Failed: {str(e)[:100]}")
                failed += 1

        # Print summary
        print("\n" + "=" * 60)
        print("Download Summary")
        print("=" * 60)
        print(f"Successful: {successful}")
        print(f"Skipped (already exist): {skipped}")
        print(f"Failed: {failed}")
        print(f"Output folder: {self.output_dir.resolve()}")
        print("=" * 60)

    def download_one(self):
        """Download one URL and return a result for interactive mode."""
        url = self.single_link
        if not url:
            raise ValueError("A single link is required")

        if self.resume and url in self.download_log["successful"]:
            item = self.download_log["successful"][url]
            title = item.get("title", "already downloaded") if isinstance(item, dict) else str(item)
            return {"status": "skipped", "title": title}

        try:
            title = self._download_media(url)
            if not title:
                return {"status": "failed", "error": "No title was returned by yt-dlp"}

            self.download_log["successful"][url] = {"title": title, "downloaded_at": datetime.now().isoformat()}
            self._save_log()
            return {"status": "success", "title": title}
        except DownloadError as exc:
            import traceback

            error_str = str(exc)
            tb_str = traceback.format_exc()

            self.download_log["failed"][url] = {
                "error": error_str,
                "traceback": tb_str,
                "failed_at": datetime.now().isoformat(),
            }
            self._save_log()

            return {"status": "failed", "error": str(exc)}

    def view_failed_downloads(self):
        """Display list of failed downloads with tracebacks."""
        failed = self.download_log.get("failed", {})

        if not failed:
            print("No failed downloads found.")
            return

        print("\n" + "=" * 60)
        print("Failed Downloads")
        print("=" * 60)
        print(f"Total failed: {len(failed)}")
        print("=" * 60)

        for idx, (url, failure_info) in enumerate(failed.items(), 1):
            print(f"\n[{idx}] URL: {url}")
            print(f"    Failed at: {failure_info.get('failed_at', 'Unknown')}")
            print(f"    Error: {failure_info.get('error', 'Unknown error')}")
            print("\n    Traceback:")
            print("    " + "\n    ".join(failure_info.get("traceback", "").split("\n")))
            print("-" * 60)

    def clear_failed_downloads(self):
        """Clear all failed downloads from the log."""
        failed_count = len(self.download_log.get("failed", {}))
        self.download_log["failed"] = {}
        self._save_log()
        print(f"Cleared {failed_count} failed download(s) from log.")

    def _download_media(self, url):
        """Download audio or video from single YouTube URL"""
        try:
            # YouTube now requires an external JS runtime plus EJS challenge solver
            # scripts for reliable extraction. We force the working Node-based path
            # and prefer the web_embedded client, which avoids the failing android_vr route.
            extractor_args = {"youtube": {"player_client": self.youtube_player_clients}}

            common_opts = {
                "js_runtimes": self.js_runtimes,
                "remote_components": self.remote_components,
                "extractor_args": extractor_args,
            }

            if self.lyrics_only:
                # Lyrics-only mode: extract info without downloading media
                ydl_opts = {
                    **common_opts,
                    "quiet": False,
                    "no_warnings": False,
                    "socket_timeout": 30,
                    "no_color": True,
                    "nocheckcertificate": True,
                    "skip_download": True,
                }
            elif self.video_only:
                # Download video only (no audio)
                ydl_opts = {
                    **common_opts,
                    "format": "best",
                    "outtmpl": str(self.output_dir / "%(title)s.%(ext)s"),
                    "quiet": False,
                    "no_warnings": False,
                    "socket_timeout": 30,
                    "progress_hooks": [self._progress_hook],
                    "no_color": True,
                    "nocheckcertificate": True,
                }
            elif self.download_video:
                # Download best video quality with audio
                ydl_opts = {
                    **common_opts,
                    "format": "best",
                    "outtmpl": str(self.output_dir / "%(title)s.%(ext)s"),
                    "quiet": False,
                    "socket_timeout": 30,
                    "progress_hooks": [self._progress_hook],
                    "no_color": True,
                    "nocheckcertificate": True,
                    "no_warnings": True,
                    "merge_output_format": "mp4",
                }
            else:
                # Download audio (default)
                ydl_opts = {
                    **common_opts,
                    "format": "best",
                    "postprocessors": [
                        {"key": "FFmpegExtractAudio", "preferredcodec": "mp3", "preferredquality": "192"}
                    ],
                    "outtmpl": str(self.output_dir / "%(title)s.%(ext)s"),
                    "quiet": False,
                    "no_warnings": True,
                    "socket_timeout": 30,
                    "progress_hooks": [self._progress_hook],
                    "no_color": True,
                    "nocheckcertificate": True,
                }

            # Interactive mode routes task results through the prompt renderer;
            # suppress yt-dlp's direct console output so it cannot overwrite input.
            ydl_opts["quiet"] = self.quiet
            if self.log_callback:
                ydl_opts["no_warnings"] = False
                ydl_opts["logger"] = YTDLPLogger(self.log_callback)
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=not self.lyrics_only)
                if info is None:
                    raise VideoExtractionError("Failed to extract video information (info returned None)")

                title = info.get("title", "Unknown")

                # Determine audio path for metadata extraction
                audio_path = self._determine_audio_path(info, title)

                # Retrieve lyrics and cover art after successful download
                lyrics_path, cover_path = self._retrieve_lyrics_and_cover(info, title, audio_path)

                # Extract and enrich metadata if enabled
                if self.enable_metadata:
                    self._extract_and_save_metadata(info, title, audio_path, lyrics_path, cover_path)

                return title

        except yt_dlp.utils.DownloadError as e:
            import traceback

            error_str = str(e)
            tb_str = traceback.format_exc()

            if "ffmpeg" in error_str.lower() or "ffprobe" in error_str.lower():
                raise FFmpegError(
                    "FFmpeg tidak ditemukan. "
                    "Install FFmpeg atau berikan path.\n"
                    "Windows: Download dari https://ffmpeg.org/download.html\n"
                    "macOS: brew install ffmpeg\n"
                    "Linux: sudo apt-get install ffmpeg"
                ) from None

            # Log full traceback for debugging in the original command-line mode.
            # Interactive mode reports a concise error beside its task number.
            if self.show_debug:
                print("\n[DEBUG] Full error traceback:")
                print(tb_str)
            raise DownloadError(f"yt-dlp error: {error_str}") from e

    def _retrieve_lyrics_and_cover(self, info: dict, title: str, audio_path: Path) -> tuple[Path | None, Path | None]:
        """
        Retrieve and save lyrics and cover art after successful download.

        This is called independently of the main download, so failures here
        won't affect the audio download success.

        Returns:
            Tuple of (lyrics_path, cover_path) or (None, None) if not found
        """
        lyrics_path = None
        cover_path = None

        try:
            # Only proceed if the audio file exists (except in lyrics-only mode)
            if not self.lyrics_only and not audio_path.exists():
                if self.log_callback:
                    self.log_callback(f"Could not find downloaded file for lyrics/cover: {audio_path.name}", "warning")
                return None, None

            # Skip lyrics if disabled
            if not self.enable_lyrics:
                if self.log_callback:
                    self.log_callback("Lyrics retrieval disabled, skipping", "info")
            else:
                # Retrieve lyrics
                try:
                    lrc_path = audio_path.with_suffix(".lrc")

                    # Skip if already exists and refresh is disabled
                    if lrc_path.exists() and not self.refresh_lyrics:
                        if self.log_callback:
                            self.log_callback(f"Lyrics already exist: {lrc_path.name}", "lyrics")
                        lyrics_path = lrc_path
                    else:
                        # Extract metadata for lyrics search
                        artist = info.get("artist") or info.get("channel") or info.get("uploader", "")
                        album = info.get("album")
                        duration = info.get("duration")

                        if self.log_callback:
                            self.log_callback(f"Retrieving lyrics for: {title} by {artist}", "lyrics")
                        else:
                            print(f"  Retrieving lyrics for: {title} by {artist}")

                        result = self.lyrics_retriever.retrieve_lyrics(
                            title=title, artist=artist, album=album, duration=duration, video_info=info
                        )

                        if result:
                            lrc_content, is_synced = result
                            sync_status = "synced" if is_synced else "plain"
                            try:
                                if save_lrc_file(lrc_content, lrc_path):
                                    lyrics_path = lrc_path
                                    if self.log_callback:
                                        self.log_callback(f"Saved lyrics ({sync_status}): {lrc_path.name}", "lyrics")
                                    else:
                                        print(f"  Saved lyrics ({sync_status}): {lrc_path.name}")
                            except LyricsRetrievalError:
                                raise
                        else:
                            if self.log_callback:
                                self.log_callback("No lyrics found from any source", "lyrics")
                            else:
                                print("  No lyrics found from any source")

                except LyricsRetrievalError as e:
                    import traceback

                    error_str = str(e)
                    tb_str = traceback.format_exc()

                    if self.log_callback:
                        self.log_callback(f"Lyrics retrieval failed: {error_str}", "warning")
                        self.log_callback(f"Raw error log:\n{tb_str}", "warning")
                    else:
                        print(f"  Lyrics retrieval failed: {error_str}")
                        print("  Raw error log:")
                        print(f"  {tb_str}")

            # Retrieve cover art (skip in lyrics-only mode)
            if self.enable_cover and not self.lyrics_only:
                try:
                    cover_path = audio_path.with_suffix(".jpg")

                    # Skip if already exists and refresh is disabled
                    if cover_path.exists() and not self.refresh_cover:
                        if self.log_callback:
                            self.log_callback(f"Cover already exists: {cover_path.name}", "cover")
                    else:
                        if self.log_callback:
                            self.log_callback("Retrieving cover art...", "cover")
                        else:
                            print("  Retrieving cover art...")

                        success = self.cover_retriever.retrieve_cover(
                            video_info=info, output_path=cover_path, refresh=self.refresh_cover
                        )

                        if success:
                            if self.log_callback:
                                self.log_callback(f"Cover saved: {cover_path.name}", "cover")
                            else:
                                print(f"  Cover saved: {cover_path.name}")
                        else:
                            if self.log_callback:
                                self.log_callback("Cover retrieval failed", "cover")
                            cover_path = None

                except CoverArtError as e:
                    if self.log_callback:
                        self.log_callback(f"Cover retrieval failed: {e!s}", "warning")
                    cover_path = None

        except (LyricsRetrievalError, CoverArtError) as e:
            # Lyrics/cover failures should never break the main download
            if self.log_callback:
                self.log_callback(f"Error in lyrics/cover retrieval: {e!s}", "warning")

        return lyrics_path, cover_path

    def _extract_and_save_metadata(
        self, info: dict, title: str, audio_path: Path, lyrics_path: Path | None = None, cover_path: Path | None = None
    ) -> None:
        """
        Extract and enrich metadata, optionally save to JSON and embed into audio file.

        This is called independently of the main download, so failures here
        won't affect the audio download success.
        """
        try:
            url = info.get("webpage_url") or info.get("url")
            if not url:
                return

            if self.log_callback:
                self.log_callback("Extracting metadata...", "metadata")

            # Extract metadata (audio file optional for non-audio providers)
            audio_file = audio_path if audio_path.exists() else None
            metadata = self.metadata_enricher.extract_metadata(url, audio_file=audio_file)

            # Save metadata JSON if enabled
            if self.save_metadata_json:
                safe_title = self._get_safe_filename(title, url)
                metadata_path = self.output_dir / f"{safe_title}.metadata.json"
                self.metadata_enricher.save_metadata_json(metadata, metadata_path)

                if self.log_callback:
                    self.log_callback(f"Metadata saved: {metadata_path.name}", "metadata")

            # Embed metadata into audio file if enabled and file exists
            if self.embed_metadata and audio_file and audio_file.exists():
                # Read lyrics from file if available and lyrics were enabled
                lyrics_text = None
                if self.enable_lyrics and lyrics_path and lyrics_path.exists():
                    try:
                        with open(lyrics_path, encoding="utf-8") as f:
                            lyrics_text = f.read()
                        if self.log_callback:
                            self.log_callback(f"Loaded lyrics for embedding: {lyrics_path.name}", "metadata")
                    except Exception as e:
                        if self.log_callback:
                            self.log_callback(f"Error reading lyrics file for embedding: {e}", "warning")

                # Check cover art
                if cover_path and cover_path.exists():
                    if self.log_callback:
                        self.log_callback(f"Cover art available for embedding: {cover_path.name}", "metadata")
                else:
                    if self.log_callback:
                        self.log_callback("No cover art available for embedding", "metadata")

                if self.log_callback:
                    self.log_callback("Embedding metadata into audio file...", "metadata")

                success = self.metadata_embedder.embed_metadata(
                    audio_file=audio_file, metadata=metadata, lyrics=lyrics_text, cover_art_path=cover_path
                )

                if success:
                    if self.log_callback:
                        self.log_callback("Metadata embedded successfully", "metadata")
                else:
                    if self.log_callback:
                        self.log_callback("Metadata embedding failed (may be unsupported format)", "warning")

            # Log summary
            summary = metadata.get_summary()
            if self.log_callback:
                self.log_callback(
                    f"Metadata: {summary['found_count']} found, {summary['not_found_count']} not found", "metadata"
                )

        except Exception as e:
            if self.log_callback:
                self.log_callback(f"Metadata extraction failed: {e!s}", "warning")

    def _progress_hook(self, d):
        """Handle download progress"""
        if d["status"] == "downloading":
            total = d.get("total_bytes", 0)
            downloaded = d.get("downloaded_bytes", 0)
            if total > 0:
                percent = (downloaded / total) * 100
                if self.log_callback and int(percent) != self._last_progress:
                    self._last_progress = int(percent)
                    self.log_callback(f"{percent:.1f}% downloaded", "process")
                elif self.show_progress:
                    print(f"  {percent:.1f}% downloaded", end="\r")
