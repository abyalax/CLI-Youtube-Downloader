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
        self.remote_components = ["ejs:github"]
        self.youtube_player_clients = ["web_embedded"]

        # Lyrics and cover art settings
        self.enable_lyrics = enable_lyrics
        self.enable_cover = enable_cover
        self.lyrics_sources = lyrics_sources
        self.lyrics_language = lyrics_language
        self.refresh_lyrics = refresh_lyrics
        self.refresh_cover = refresh_cover

        # Initialize retrievers
        self.lyrics_retriever = LyricsRetriever(
            enable_lyrics=enable_lyrics, sources=lyrics_sources, language=lyrics_language, log_callback=log_callback
        )
        self.cover_retriever = CoverArtRetriever(enable_cover=enable_cover, log_callback=log_callback)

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
                with open(self.log_file, "r", encoding="utf-8") as f:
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
            with open(self.links_file, "r", encoding="utf-8") as f:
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
            print(f"\n    Traceback:")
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
                    "format": "bestvideo",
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
                    "format": "bestvideo+bestaudio/best",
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
                    "format": "bestaudio/best",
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

                # Retrieve lyrics and cover art after successful download
                self._retrieve_lyrics_and_cover(info, title)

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
                )

            # Log full traceback for debugging in the original command-line mode.
            # Interactive mode reports a concise error beside its task number.
            if self.show_debug:
                print("\n[DEBUG] Full error traceback:")
                print(tb_str)
            raise DownloadError(f"yt-dlp error: {error_str}")

    def _retrieve_lyrics_and_cover(self, info: dict, title: str):
        """
        Retrieve and save lyrics and cover art after successful download.

        This is called independently of the main download, so failures here
        won't affect the audio download success.
        """
        try:
            # Determine the actual output filename
            # For audio downloads, yt-dlp converts to .mp3
            # For video downloads, it keeps the original format or .mp4
            # For lyrics-only mode, we'll use .lrc directly
            if self.lyrics_only:
                # Lyrics-only mode: use .lrc as the base filename
                safe_title = self._get_safe_filename(title, info.get("webpage_url", ""))
                audio_path = self.output_dir / safe_title  # Will append .lrc later
            elif self.download_video or self.video_only:
                # Video mode - use the actual downloaded file
                # This is a simplification; in practice we'd need to find the actual file
                audio_ext = "mp4" if self.download_video else info.get("ext", "mp4")
                safe_title = self._get_safe_filename(title, info.get("webpage_url", ""))
                audio_filename = f"{safe_title}.{audio_ext}"
                audio_path = self.output_dir / audio_filename
            else:
                # Audio mode - always .mp3 after conversion
                audio_ext = "mp3"
                safe_title = self._get_safe_filename(title, info.get("webpage_url", ""))
                audio_filename = f"{safe_title}.{audio_ext}"
                audio_path = self.output_dir / audio_filename

            # Only proceed if the audio file exists (except in lyrics-only mode)
            if not self.lyrics_only and not audio_path.exists():
                # Try to find the actual file (might have different extension)
                found_file = None
                for ext in ["mp3", "mp4", "webm", "m4a"]:
                    test_path = self.output_dir / f"{safe_title}.{ext}"
                    if test_path.exists():
                        found_file = test_path
                        audio_ext = ext
                        break

                if not found_file:
                    if self.log_callback:
                        self.log_callback(f"Could not find downloaded file for lyrics/cover: {safe_title}", "warning")
                    return
                else:
                    audio_path = found_file

            # Retrieve lyrics
            if self.enable_lyrics:
                try:
                    lrc_path = audio_path.with_suffix(".lrc")

                    # Skip if already exists and refresh is disabled
                    if lrc_path.exists() and not self.refresh_lyrics:
                        if self.log_callback:
                            self.log_callback(f"Lyrics already exist: {lrc_path.name}", "lyrics")
                    else:
                        # Extract metadata for lyrics search
                        artist = info.get("artist") or info.get("channel") or info.get("uploader", "")
                        album = info.get("album")
                        duration = info.get("duration")

                        if not self.log_callback:
                            print(f"  Retrieving lyrics for: {title} by {artist}")

                        result = self.lyrics_retriever.retrieve_lyrics(
                            title=title, artist=artist, album=album, duration=duration, video_info=info
                        )

                        if result:
                            lrc_content, is_synced = result
                            sync_status = "synced" if is_synced else "plain"
                            try:
                                if save_lrc_file(lrc_content, lrc_path):
                                    if self.log_callback:
                                        self.log_callback(f"Saved lyrics ({sync_status}): {lrc_path.name}", "lyrics")
                                    else:
                                        print(f"  Saved lyrics ({sync_status}): {lrc_path.name}")
                            except LyricsRetrievalError as e:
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
                        print(f"  Raw error log:")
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
                        success = self.cover_retriever.retrieve_cover(
                            video_info=info, output_path=cover_path, refresh=self.refresh_cover
                        )

                        if not success and self.log_callback:
                            self.log_callback("Cover retrieval failed", "cover")

                except CoverArtError as e:
                    if self.log_callback:
                        self.log_callback(f"Cover retrieval failed: {e!s}", "warning")

        except (LyricsRetrievalError, CoverArtError) as e:
            # Lyrics/cover failures should never break the main download
            if self.log_callback:
                self.log_callback(f"Error in lyrics/cover retrieval: {e!s}", "warning")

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
