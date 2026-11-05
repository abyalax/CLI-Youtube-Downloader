import queue
import threading
from pathlib import Path

from youtube_downloader.downloader import YouTubeMediaDownloader
from youtube_downloader.interactive.prompts import (
    _is_valid_url,
    _normalise_command,
    _read_prompt,
)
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
        self.jobs = queue.Queue()
        self.lock = threading.Lock()
        self.next_id = 1
        self.active = None
        self.completed = 0
        self.succeeded = 0
        self.skipped = 0
        self.failed = 0
        self.notifications = queue.Queue()
        self.worker = threading.Thread(
            target=self._work, name="youtube-downloader", daemon=False
        )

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
                )
                result = downloader.download_one()
            except Exception as exc:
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
                self.notify(
                    f"[Task #{task_id}] Skipped (already downloaded): {result['title']}"
                )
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
            f"{('task #' + str(active) + ' downloading') if active else 'idle'}; "
            f"completed={completed}, success={succeeded}, skipped={skipped}, failed={failed}"
        )

    def status(self):
        print(self.status_text())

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
    )
    manager.start()
    terminal = LayeredTerminal(manager)
    terminal.start()

    terminal.add("YouTube background downloader")
    terminal.add(f"Output directory: {Path(output_dir).resolve()}")
    terminal.add(
        "Paste a URL and press Enter. Commands use / and Tab provides autocomplete."
    )
    terminal.add(
        f"Default type: {default_mode}. Change it with :type audio, :type video, or :type video-only."
    )

    try:
        while True:
            try:
                url = _read_prompt("URL (or command): ", manager, terminal).strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except Exception as exc:
                terminal.add(f"Input error: {exc}")
                continue

            if not url:
                continue
            try:
                command, argument = _normalise_command(url)
                if command:
                    if command in {"/quit", "/exit"}:
                        if argument:
                            terminal.add(
                                f"Invalid value for {command}. Usage: {command}"
                            )
                        else:
                            break
                    elif command == "/status":
                        terminal.add(
                            manager.status_text() if not argument else "Usage: /status"
                        )
                    elif command in {"/type", "/mode"}:
                        requested = argument.lower().replace("video only", "video-only")
                        if not requested:
                            terminal.add(f"Current default type: {default_mode}")
                        elif requested in {"audio", "video", "video-only"}:
                            default_mode = requested
                            terminal.add(f"Default type changed to: {default_mode}")
                        else:
                            terminal.add(
                                "Invalid type. Use: /type audio | /type video | /type video-only"
                            )
                    elif command == "/directory":
                        if argument:
                            manager.set_output_dir(argument.strip('"'))
                        else:
                            terminal.add(
                                f"Current directory: {Path(manager.output_dir).resolve()}"
                            )
                    elif command == "/help":
                        terminal.add(
                            "Commands: /type [audio|video|video-only], /directory [path], /status, /help, /quit"
                        )
                    else:
                        terminal.add(
                            f"Unknown command: {command}. Use /help or press Tab for autocomplete."
                        )
                    continue

                if not _is_valid_url(url):
                    terminal.add(
                        "Invalid URL. Paste a complete http:// or https:// video URL."
                    )
                    continue
                manager.add(url, default_mode)
            except Exception as exc:
                terminal.add(f"Operation error: {exc}")
    finally:
        manager.close()
        terminal._collect_notifications()
        summary = manager.status_text()
        terminal.stop()
        print(f"Interactive downloader closed. {summary}")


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
                )
                result = downloader.download_one()
            except Exception as exc:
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
                self.notify(
                    f"[Task #{task_id}] Skipped (already downloaded): {result['title']}"
                )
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
        return (
            f"Status: {self.jobs.qsize()} queued, "
            f"{('task #' + str(active) + ' downloading') if active else 'idle'}; "
            f"completed={completed}, success={succeeded}, skipped={skipped}"
        )

    def status(self):
        print(self.status_text())

    def close(self):
        self.jobs.join()
        self.jobs.put(None)
        self.jobs.join()
        self.worker.join()
