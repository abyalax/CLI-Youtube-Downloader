
import os
import queue
import sys
import time

from youtube_downloader.interactive.prompts import _command_suggestions


class LayeredTerminal:
    """Fixed terminal layers: index at top, dim logs in the middle, prompt at bottom."""

    DIM = "\x1b[2m"
    RESET = "\x1b[0m"

    def __init__(self, manager):
        self.manager = manager
        self.reports = []
        self.process_logs = []
        self.active = False
        self._last_render_key = None
        self._last_paint_at = 0.0

    def start(self):
        self.active = True
        sys.stdout.write("\x1b[?1049h\x1b[?25l")
        sys.stdout.write("\x1b[?7l")
        sys.stdout.flush()

    def stop(self):
        if self.active:
            sys.stdout.write("\x1b[0m\x1b[?7h\x1b[?25h\x1b[?1049l")
            sys.stdout.flush()
            self.active = False

    def _collect_notifications(self):
        while True:
            try:
                layer, message = self.manager.notifications.get_nowait()
                if layer == "process":
                    self.process_logs.append(message)
                else:
                    self.reports.append(message)
            except queue.Empty:
                return

    def render(self, prompt="", typed=""):
        self._collect_notifications()
        try:
            size = os.get_terminal_size()
            width, height = size.columns, size.lines
        except OSError:
            width, height = 100, 25

        key = (
            width,
            height,
            prompt,
            typed,
            int(time.monotonic() * 2) % 2 == 0,
            self.manager.status_text(),
            len(self.reports),
            len(self.process_logs),
        )
        now = time.monotonic()
        # Repaint periodically as well as on data changes. Windows terminals can
        # invalidate an alternate-screen buffer when the window loses focus.
        if key == self._last_render_key and now - self._last_paint_at < 0.5:
            return
        self._last_render_key = key
        self._last_paint_at = now

        cursor_on = key[4]
        input_line = f"URL > {typed}{'|' if cursor_on else ' '}"[:width]
        suggestions = _command_suggestions(typed)
        suggestion_line = (
            f"Suggestions: {'  '.join(suggestions)}  [Tab to complete]"
            if suggestions
            else ""
        )
        report_height = max(3, (height - 5) // 2)
        process_height = max(1, height - report_height - 5)
        reports = self.reports[-report_height:]
        processes = self.process_logs[-process_height:]

        body = [
            input_line.ljust(width),
            f"{self.DIM}{suggestion_line[:width]}{self.RESET}"
            if suggestion_line
            else "",
            "Download Report",
        ]
        body.extend(f"{self.DIM}{line}{self.RESET}" for line in reports)
        body.extend(["" for _ in range(max(0, report_height - len(reports)))])
        body.append("YT-DLP Process")
        body.extend(f"{self.DIM}{line}{self.RESET}" for line in processes)
        body.extend(["" for _ in range(max(0, process_height - len(processes)))])
        body.append(f"Status: {key[5]}")

        sys.stdout.write("\x1b[H\x1b[2J" + "\n".join(body[:height]))
        cursor_column = min(width, len("URL > ") + len(typed) + 1)
        sys.stdout.write(f"\x1b[1;{cursor_column}H")
        sys.stdout.flush()

    def add(self, message):
        self.reports.append(message)

