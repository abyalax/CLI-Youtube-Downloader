import os
import queue
import sys
import time

from youtube_downloader.interactive.prompts import _command_suggestions

if os.name == "nt":
    import ctypes

    kernel32 = ctypes.windll.kernel32

    ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
    STD_OUTPUT_HANDLE = -11

    class CONSOLE_CURSOR_INFO(ctypes.Structure):
        _fields_ = [("dwSize", ctypes.c_int), ("bVisible", ctypes.c_int)]

    def enable_vt_mode():
        """Enable VT mode on Windows for ANSI escape code support."""
        handle = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        mode = ctypes.c_uint32()
        kernel32.GetConsoleMode(handle, ctypes.byref(mode))
        kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)

    def show_cursor():
        """Show cursor using Windows Console API."""
        handle = kernel32.GetStdHandle(STD_OUTPUT_HANDLE)
        cursor_info = CONSOLE_CURSOR_INFO()
        kernel32.GetConsoleCursorInfo(handle, ctypes.byref(cursor_info))
        cursor_info.bVisible = 1
        kernel32.SetConsoleCursorInfo(handle, ctypes.byref(cursor_info))

    enable_vt_mode()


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
        sys.stdout.write("\x1b[?1049h")
        sys.stdout.write("\x1b[?7l")
        sys.stdout.write("\x1b[?25h")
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

        status_text = self.manager.status_text()
        key = (width, height, prompt, typed, status_text, len(self.reports), len(self.process_logs))
        now = time.monotonic()
        # Repaint periodically as well as on data changes. Windows terminals can
        # invalidate an alternate-screen buffer when the window loses focus.
        if key == self._last_render_key and now - self._last_paint_at < 0.5:
            return
        self._last_render_key = key
        self._last_paint_at = now

        # Calculate section heights
        header_height = 1
        url_section_height = 2
        footer_height = 1
        separator_height = 3  # 3 separator lines total
        report_fixed_lines = 6  # Title + 5 info lines
        process_title_lines = 1  # "YT-DLP Process"

        # Fixed components total
        fixed_total = (
            header_height
            + url_section_height
            + footer_height
            + separator_height
            + report_fixed_lines
            + process_title_lines
        )

        # Available space for dynamic content
        available_height = height - fixed_total

        # Ensure minimum space for dynamic content
        if available_height < 4:
            # Reduce report info lines if terminal is too small
            reduction = 4 - available_height
            report_fixed_lines = max(2, report_fixed_lines - reduction)
            available_height = height - (
                header_height
                + url_section_height
                + footer_height
                + separator_height
                + report_fixed_lines
                + process_title_lines
            )

        report_section_height = max(2, available_height // 2)
        process_section_height = max(2, available_height - report_section_height)

        input_line = f"URL > {typed}"[:width]
        suggestions = _command_suggestions(typed)
        suggestion_line = f"Suggestions: {'  '.join(suggestions)}  [Tab to complete]" if suggestions else ""

        # Get info from manager
        output_dir = str(self.manager.output_dir)
        default_type = self.manager.default_mode

        reports = self.reports[-report_section_height:]
        processes = self.process_logs[-process_section_height:]

        # Build the layout
        body = []

        # Header / Tab Bar
        header = "─" * width
        body.append(f"{self.DIM}{header}{self.RESET}")

        # URL Input Section
        body.append(input_line.ljust(width))
        if suggestion_line:
            body.append(f"{self.DIM}{suggestion_line[:width]}{self.RESET}")
        else:
            body.append("")

        # Separator
        body.append(f"{self.DIM}{'─' * width}{self.RESET}")

        # Download Report Section
        body.append("Download Report")
        body.append(f"{self.DIM}YouTube background downloader{self.RESET}")
        body.append(f"{self.DIM}Output directory: {output_dir}{self.RESET}")
        if report_fixed_lines >= 5:
            body.append(
                f"{self.DIM}Paste a URL and press Enter. Commands use / and Tab provides autocomplete.{self.RESET}"
            )
            body.append(f"{self.DIM}Default type: {default_type}{self.RESET}")
            body.append(f"{self.DIM}Available types: audio, video, video-only, lyrics-only{self.RESET}")
        elif report_fixed_lines >= 4:
            body.append(f"{self.DIM}Default type: {default_type}{self.RESET}")
            body.append(f"{self.DIM}Available types: audio, video, video-only, lyrics-only{self.RESET}")
        elif report_fixed_lines >= 3:
            body.append(f"{self.DIM}Default type: {default_type}{self.RESET}")

        # Fill report section with reports
        for _ in range(max(0, report_section_height - len(reports))):
            body.append("")
        body.extend(f"{self.DIM}{line}{self.RESET}" for line in reports)

        # Separator
        body.append(f"{self.DIM}{'─' * width}{self.RESET}")

        # Process Section
        body.append("YT-DLP Process")
        body.extend(f"{self.DIM}{line}{self.RESET}" for line in processes)
        body.extend(["" for _ in range(max(0, process_section_height - len(processes)))])

        # Separator
        body.append(f"{self.DIM}{'─' * width}{self.RESET}")

        # Footer / Status Bar (always add this last)
        body.append(f"{self.DIM}{status_text}{self.RESET}")

        # Ensure we don't exceed terminal height by trimming from process section if needed
        # Footer is at the end, so we must preserve it
        footer_line_count = 1
        while len(body) > height:
            # Find process section start (after "YT-DLP Process")
            process_idx = next((i for i, line in enumerate(body) if "YT-DLP Process" in line), -1)
            # Find separator before footer
            footer_sep_idx = next(
                (
                    i
                    for i, line in enumerate(body)
                    if i > 0 and i < len(body) - 1 and line.startswith(f"{self.DIM}─") and i > process_idx
                ),
                -1,
            )

            if process_idx >= 0 and process_idx + 1 < len(body) - footer_line_count:
                # Remove lines from process section (not the title, not the footer)
                # Check if there are content lines in process section
                process_content_idx = process_idx + 1
                if process_content_idx < len(body) - footer_line_count and body[process_content_idx].strip():
                    body.pop(process_content_idx)
                else:
                    # No more content in process section, remove empty lines from report section
                    empty_idx = next((i for i, line in enumerate(body) if line.strip() == "" and i < process_idx), -1)
                    if empty_idx >= 0:
                        body.pop(empty_idx)
                    else:
                        break
            else:
                # Last resort: remove empty lines from report section (before process section)
                empty_idx = next((i for i, line in enumerate(body) if line.strip() == "" and i < process_idx), -1)
                if empty_idx >= 0:
                    body.pop(empty_idx)
                else:
                    break

        # Final safety check: ensure footer is present
        footer_text = f"{self.DIM}{status_text}{self.RESET}"
        if not body or footer_text not in body[-1]:
            # Remove last line if it's not the footer
            if body and body[-1] != footer_text:
                body.pop()
            # Add footer at the end
            body.append(footer_text)
            # If still too long, remove from process section
            while len(body) > height:
                process_idx = next((i for i, line in enumerate(body) if "YT-DLP Process" in line), -1)
                if process_idx >= 0 and process_idx + 1 < len(body) - 1:
                    body.pop(process_idx + 1)
                else:
                    break

        sys.stdout.write("\x1b[H\x1b[2J" + "\n".join(body[:height]))
        cursor_column = min(width, len("URL > ") + len(typed) + 1)
        sys.stdout.write(f"\x1b[{header_height + 1};{cursor_column}H")
        sys.stdout.write("\x1b[?25h")
        if os.name == "nt":
            show_cursor()
        sys.stdout.flush()

    def add(self, message):
        self.reports.append(message)
