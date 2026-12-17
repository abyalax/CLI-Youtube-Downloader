import contextlib
import io
import queue
import threading
from pathlib import Path

from youtube_downloader.downloader import YouTubeMediaDownloader
from youtube_downloader.exceptions import YouTubeDownloaderError
from youtube_downloader.interactive.prompts import _is_valid_url, _normalise_command, _read_prompt
from youtube_downloader.interactive.terminal import LayeredTerminal


class InteractiveDownloadManager:
    """Queue downloads while keeping the terminal prompt responsive."""

    def __init__(
        self,
        output_dir,
        resume=True,
        ffmpeg_path=None,
        enable_lyrics=True,
        enable_cover=True,
        lyrics_sources=None,
        lyrics_language="en",
        refresh_lyrics=False,
        refresh_cover=False,
        enable_metadata=True,
        metadata_providers=None,
        save_metadata_json=True,
        embed_metadata=True,
    ):
        self.output_dir = output_dir
        self.resume = resume
        self.ffmpeg_path = ffmpeg_path
        self.enable_lyrics = enable_lyrics
        self.enable_cover = enable_cover
        self.lyrics_sources = lyrics_sources
        self.lyrics_language = lyrics_language
        self.refresh_lyrics = refresh_lyrics
        self.refresh_cover = refresh_cover
        self.enable_metadata = enable_metadata
        self.metadata_providers = metadata_providers
        self.save_metadata_json = save_metadata_json
        self.embed_metadata = embed_metadata
        self.default_mode = "audio"
        self.jobs = queue.Queue()
        self.lock = threading.Lock()
        self.next_id = 1
        self.active = None
        self.completed = 0
        self.succeeded = 0
        self.skipped = 0
        self.failed = 0
        self.notifications = queue.Queue()
        self.worker = threading.Thread(target=self._work, name="youtube-downloader", daemon=False)

    def start(self):
        self.worker.start()

    def add(self, url, mode):
        with self.lock:
            task_id = self.next_id
            self.next_id += 1
        self.jobs.put((task_id, url, mode))
        self.notify(f"Queued task #{task_id}: {url} [{mode}]")

    def set_output_dir(self, output_dir):
        path = Path(output_dir).expanduser()
        path.mkdir(parents=True, exist_ok=True)
        with self.lock:
            self.output_dir = path
        self.notify(f"Output directory changed to: {path.resolve()}")

    def set_metadata_enabled(self, enabled: bool):
        """Enable or disable metadata extraction."""
        with self.lock:
            self.enable_metadata = enabled
        status = "enabled" if enabled else "disabled"
        self.notify(f"Metadata extraction {status}")

    def set_embed_enabled(self, enabled: bool):
        """Enable or disable metadata embedding."""
        with self.lock:
            self.embed_metadata = enabled
        status = "enabled" if enabled else "disabled"
        self.notify(f"Metadata embedding {status}")

    def set_save_metadata_enabled(self, enabled: bool):
        """Enable or disable metadata JSON saving."""
        with self.lock:
            self.save_metadata_json = enabled
        status = "enabled" if enabled else "disabled"
        self.notify(f"Metadata JSON saving {status}")

    def set_metadata_providers(self, providers: list[str] | None):
        """Set metadata providers to use."""
        with self.lock:
            self.metadata_providers = providers
        if providers:
            self.notify(f"Metadata providers: {', '.join(providers)}")
        else:
            self.notify("Metadata providers: default (all)")

    def get_metadata_status(self) -> str:
        """Get current metadata settings status."""
        with self.lock:
            metadata_status = "enabled" if self.enable_metadata else "disabled"
            embed_status = "enabled" if self.embed_metadata else "disabled"
            save_status = "enabled" if self.save_metadata_json else "disabled"
            providers = self.metadata_providers if self.metadata_providers else "default (all)"

        return (
            f"Metadata extraction: {metadata_status}\n"
            f"Metadata embedding: {embed_status}\n"
            f"Metadata JSON saving: {save_status}\n"
            f"Metadata providers: {providers}"
        )

    def notify(self, message, layer="report"):
        """Send worker messages to the prompt renderer instead of printing directly."""
        self.notifications.put((layer, message))

    def _work(self):
        while True:
            task = self.jobs.get()
            if task is None:
                self.jobs.task_done()
                return

            task_id, url, mode = task
            with self.lock:
                self.active = task_id
                task_output_dir = self.output_dir
            self.notify(f"[Task #{task_id}] Started: {url} ({mode})")

            try:
                downloader = YouTubeMediaDownloader(
                    links_file=None,
                    output_dir=task_output_dir,
                    resume=self.resume,
                    ffmpeg_path=self.ffmpeg_path,
                    single_link=url,
                    download_video=mode in ("video", "video-only"),
                    video_only=mode == "video-only",
                    lyrics_only=mode == "lyrics-only",
                    show_debug=False,
                    show_progress=False,
                    quiet=False,
                    log_callback=self.notify,
                    enable_lyrics=self.enable_lyrics,
                    enable_cover=self.enable_cover,
                    lyrics_sources=self.lyrics_sources,
                    lyrics_language=self.lyrics_language,
                    refresh_lyrics=self.refresh_lyrics,
                    refresh_cover=self.refresh_cover,
                    enable_metadata=self.enable_metadata,
                    metadata_providers=self.metadata_providers,
                    metadata_api_keys=None,
                    save_metadata_json=self.save_metadata_json,
                    embed_metadata=self.embed_metadata,
                )
                result = downloader.download_one()
            except YouTubeDownloaderError as exc:
                result = {"status": "failed", "error": str(exc)}

            with self.lock:
                self.active = None
                self.completed += 1
                if result["status"] == "success":
                    self.succeeded += 1
                elif result["status"] == "skipped":
                    self.skipped += 1
                else:
                    self.failed += 1

            if result["status"] == "success":
                self.notify(f"[Task #{task_id}] Success: {result['title']}")
            elif result["status"] == "skipped":
                self.notify(f"[Task #{task_id}] Skipped (already downloaded): {result['title']}")
            else:
                self.notify(f"[Task #{task_id}] Failed: {result['error']}")
            self.jobs.task_done()

    def status_text(self):
        with self.lock:
            active = self.active
            completed = self.completed
            succeeded = self.succeeded
            skipped = self.skipped
            failed = self.failed

        queued = self.jobs.qsize()
        queued_text = f"{queued} queued, " if queued > 0 else ""

        return (
            f"Status: {queued_text}"
            f"{('downloading task #' + str(active)) if active else 'idle'}; "
            f"completed={completed}, success={succeeded}, skipped={skipped}, failed={failed}"
        )

    def status(self):
        print(self.status_text())

    def view_failed(self):
        """View failed downloads and send output to terminal via notifications."""
        with self.lock:
            task_output_dir = self.output_dir

        # Create a temporary downloader instance to view failed downloads
        viewer = YouTubeMediaDownloader(
            links_file=None,
            output_dir=task_output_dir,
            resume=self.resume,
            ffmpeg_path=self.ffmpeg_path,
            single_link=None,
            download_video=False,
            video_only=False,
            lyrics_only=False,
            enable_lyrics=False,
            enable_cover=False,
            lyrics_sources=None,
            lyrics_language="en",
            refresh_lyrics=False,
            refresh_cover=False,
        )

        # Capture the output and send via notifications
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            viewer.view_failed_downloads()

        output = buffer.getvalue()
        for line in output.split("\n"):
            if line.strip():
                self.notify(line, "report")

    def clear_failed(self):
        """Clear failed downloads and send output to terminal via notifications."""
        with self.lock:
            task_output_dir = self.output_dir

        # Create a temporary downloader instance to clear failed downloads
        viewer = YouTubeMediaDownloader(
            links_file=None,
            output_dir=task_output_dir,
            resume=self.resume,
            ffmpeg_path=self.ffmpeg_path,
            single_link=None,
            download_video=False,
            video_only=False,
            lyrics_only=False,
            enable_lyrics=False,
            enable_cover=False,
            lyrics_sources=None,
            lyrics_language="en",
            refresh_lyrics=False,
            refresh_cover=False,
        )

        # Capture the output and send via notifications
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            viewer.clear_failed_downloads()

        output = buffer.getvalue()
        for line in output.split("\n"):
            if line.strip():
                self.notify(line, "report")

    def close(self):
        self.jobs.join()
        self.jobs.put(None)
        self.jobs.join()
        self.worker.join()


def interactive_mode(
    output_dir,
    resume=True,
    ffmpeg_path=None,
    default_mode="audio",
    enable_lyrics=True,
    enable_cover=True,
    lyrics_sources=None,
    lyrics_language="en",
    refresh_lyrics=False,
    refresh_cover=False,
    enable_metadata=True,
    metadata_providers=None,
    save_metadata_json=True,
    embed_metadata=True,
):
    """Run the terminal-agent-style queue."""
    manager = InteractiveDownloadManager(
        output_dir,
        resume,
        ffmpeg_path,
        enable_lyrics,
        enable_cover,
        lyrics_sources,
        lyrics_language,
        refresh_lyrics,
        refresh_cover,
        enable_metadata,
        metadata_providers,
        save_metadata_json,
        embed_metadata,
    )
    manager.default_mode = default_mode
    manager.start()
    terminal = LayeredTerminal(manager)
    terminal.start()

    terminal.add("YouTube background downloader")
    terminal.add(f"Output directory: {Path(output_dir).resolve()}")
    terminal.add("Paste a URL and press Enter. Commands use / and Tab provides autocomplete.")
    terminal.add(
        f"Default type: {default_mode}. Change it with :type audio, :type video, :type video-only, or :type lyrics-only."
    )

    try:
        while True:
            try:
                url = _read_prompt("URL (or command): ", manager, terminal).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except OSError as exc:
                terminal.add(f"Input error: {exc}")
                continue

            if not url:
                continue
            try:
                command, argument = _normalise_command(url)
                if command:
                    if command in {"/quit", "/exit"}:
                        if argument:
                            terminal.add(f"Invalid value for {command}. Usage: {command}")
                        else:
                            break
                    elif command == "/status":
                        terminal.add(manager.status_text() if not argument else "Usage: /status")
                    elif command == "/failed":
                        if argument:
                            terminal.add("Usage: /failed")
                        else:
                            manager.view_failed()
                    elif command == "/clear-failed":
                        if argument:
                            terminal.add("Usage: /clear-failed")
                        else:
                            manager.clear_failed()
                    elif command in {"/type", "/mode"}:
                        requested = (
                            argument.lower().replace("video only", "video-only").replace("lyrics only", "lyrics-only")
                        )
                        if not requested:
                            terminal.add(f"Current default type: {default_mode}")
                        elif requested in {"audio", "video", "video-only", "lyrics-only"}:
                            default_mode = requested
                            manager.default_mode = requested
                            terminal.add(f"Default type changed to: {default_mode}")
                        else:
                            terminal.add(
                                "Invalid type. Use: /type audio | /type video | /type video-only | /type lyrics-only"
                            )
                    elif command == "/directory":
                        if argument:
                            manager.set_output_dir(argument.strip('"'))
                        else:
                            terminal.add(f"Current directory: {Path(manager.output_dir).resolve()}")
                    elif command == "/help":
                        terminal.add(
                            "Commands: /type [audio|video|video-only|lyrics-only], /directory [path], /status, /failed, /clear-failed, /metadata [on|off], /embed [on|off], /save-metadata [on|off], /providers [list], /help, /quit"
                        )
                    elif command == "/metadata":
                        if not argument:
                            terminal.add(f"Metadata extraction: {'enabled' if manager.enable_metadata else 'disabled'}")
                        elif argument.lower() in {"on", "true", "yes", "1"}:
                            manager.set_metadata_enabled(True)
                        elif argument.lower() in {"off", "false", "no", "0"}:
                            manager.set_metadata_enabled(False)
                        else:
                            terminal.add("Usage: /metadata on|off")
                    elif command == "/embed":
                        if not argument:
                            terminal.add(f"Metadata embedding: {'enabled' if manager.embed_metadata else 'disabled'}")
                        elif argument.lower() in {"on", "true", "yes", "1"}:
                            manager.set_embed_enabled(True)
                        elif argument.lower() in {"off", "false", "no", "0"}:
                            manager.set_embed_enabled(False)
                        else:
                            terminal.add("Usage: /embed on|off")
                    elif command == "/save-metadata":
                        if not argument:
                            terminal.add(
                                f"Metadata JSON saving: {'enabled' if manager.save_metadata_json else 'disabled'}"
                            )
                        elif argument.lower() in {"on", "true", "yes", "1"}:
                            manager.set_save_metadata_enabled(True)
                        elif argument.lower() in {"off", "false", "no", "0"}:
                            manager.set_save_metadata_enabled(False)
                        else:
                            terminal.add("Usage: /save-metadata on|off")
                    elif command == "/providers":
                        if not argument:
                            terminal.add(manager.get_metadata_status())
                        else:
                            # Parse provider list
                            providers = [p.strip() for p in argument.split()]
                            valid_providers = [
                                "youtube",
                                "musicbrainz",
                                "discogs",
                                "spotify",
                                "lastfm",
                                "wikidata",
                                "acoustid",
                                "audio_properties",
                            ]
                            if all(p in valid_providers for p in providers):
                                manager.set_metadata_providers(providers)
                            else:
                                terminal.add(f"Invalid providers. Valid: {', '.join(valid_providers)}")
                    else:
                        terminal.add(f"Unknown command: {command}. Use /help or press Tab for autocomplete.")
                    continue

                if not _is_valid_url(url):
                    terminal.add("Invalid URL. Paste a complete http:// or https:// video URL.")
                    continue
                manager.add(url, default_mode)
            except YouTubeDownloaderError as exc:
                terminal.add(f"Operation error: {exc}")
    finally:
        manager.close()
        terminal._collect_notifications()
        summary = manager.status_text()
        terminal.stop()
        print(f"Interactive downloader closed. {summary}")
