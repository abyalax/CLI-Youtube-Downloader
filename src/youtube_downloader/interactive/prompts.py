import os
import queue
import sys
import time
from urllib.parse import urlparse

COMMANDS = [
    "/type",
    "/directory",
    "/status",
    "/help",
    "/quit",
    "/exit",
    "/mode",
    "/failed",
    "/clear-failed",
    "/metadata",
    "/embed",
    "/save-metadata",
    "/providers",
]


def _command_suggestions(value):
    """Return visible slash-command suggestions for the current input."""
    if not value.startswith("/"):
        return []
    command, separator, argument = value.partition(" ")
    if separator:
        command = command.lower()
        if command in {"/type", "/mode"}:
            return [
                f"{command} {item}"
                for item in ("audio", "video", "video-only", "lyrics-only")
                if item.startswith(argument.lower())
            ]
        if command == "/directory":
            return [f"{command} .", f"{command} <path>"] if not argument else []
        if command in {"/metadata", "/embed", "/save-metadata"}:
            return [f"{command} {item}" for item in ("on", "off") if item.startswith(argument.lower())]
        if command == "/providers":
            return [f"{command} <providers>"] if not argument else []
        return []
    return [command for command in COMMANDS if command.startswith(value.lower())]


def _common_prefix(values):
    """Find the longest shared prefix for autocomplete candidates."""
    if not values:
        return ""
    common = values[0]
    for candidate in values[1:]:
        while not candidate.startswith(common):
            common = common[:-1]
    return common


def _autocomplete_command(value):
    """Complete slash commands when Tab is pressed in the URL prompt."""
    if not value.startswith("/"):
        return value

    command, separator, argument = value.partition(" ")
    if separator:
        command = command.lower()
        if command in {"/type", "/mode"}:
            values = ["audio", "video", "video-only", "lyrics-only"]
            matches = [f"{command} {item}" for item in values if item.startswith(argument.lower())]
            if len(matches) == 1:
                return matches[0] + " "
            return _common_prefix(matches) if matches else value
        if command == "/directory" and not argument:
            return "/directory ."
        if command in {"/metadata", "/embed", "/save-metadata"}:
            values = ["on", "off"]
            matches = [f"{command} {item}" for item in values if item.startswith(argument.lower())]
            if len(matches) == 1:
                return matches[0] + " "
            return _common_prefix(matches) if matches else value
        return value

    matches = [command for command in COMMANDS if command.startswith(value.lower())]
    if not matches:
        return value
    if len(matches) == 1:
        return matches[0] + " "

    return _common_prefix(matches)


def _flush_notifications(manager):
    """Print completed background events only from the foreground prompt thread."""
    while True:
        try:
            _, message = manager.notifications.get_nowait()
            print(f"\n{message}")
        except queue.Empty:
            return


def _normalise_command(value):
    """Return (command, argument) while accepting old colon aliases."""
    value = value.strip()
    if value.lower() in {"quit", "exit"}:
        return "/quit", ""
    if value.startswith(":"):
        value = "/" + value[1:]
    if not value.startswith("/"):
        return "", ""
    parts = value.split(None, 1)
    command = parts[0].lower()
    argument = parts[1].strip() if len(parts) == 2 else ""
    return command, argument


def _is_valid_url(value):
    """Reject empty/non-URL input before it reaches yt-dlp."""
    if not isinstance(value, str) or not value.strip():
        return False

    parsed = urlparse(value.strip())
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def _flush_prompt_notifications(prompt, typed, manager):
    messages = []
    while True:
        try:
            _, message = manager.notifications.get_nowait()
            messages.append(message)
        except queue.Empty:
            break
    if not messages:
        return

    # Clear the current line, print events, then redraw the prompt and typed text.
    line_width = len(prompt) + len(typed) + 2
    sys.stdout.write("\r" + (" " * line_width) + "\r")
    for message in messages:
        sys.stdout.write(f"{message}\n")
    sys.stdout.write(prompt + "".join(typed))
    sys.stdout.flush()


def _read_prompt(prompt, manager, terminal=None):
    """Read input without allowing worker messages to overwrite it on Windows."""
    if os.name != "nt" or terminal is None:
        value = input(prompt)
        _flush_notifications(manager)
        return value

    import msvcrt

    typed = []
    while True:
        terminal.render(prompt, "".join(typed))
        if not msvcrt.kbhit():
            time.sleep(0.05)
            continue

        char = msvcrt.getwch()
        if char in ("\r", "\n"):
            return "".join(typed)
        if char == "\003":
            raise KeyboardInterrupt
        if char == "\b":
            if typed:
                typed.pop()
            continue
        if char == "\t":
            typed = list(_autocomplete_command("".join(typed)))
            continue
        if char in ("\x00", "\xe0"):
            msvcrt.getwch()  # Consume the second byte of a special key.
            continue
        typed.append(char)
