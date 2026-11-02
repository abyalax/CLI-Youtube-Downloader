
class YTDLPLogger:
    """Route yt-dlp's native logger messages into the process layer."""

    def __init__(self, callback):
        self.callback = callback

    def debug(self, message):
        if message:
            self.callback(message, "process")

    def info(self, message):
        if message:
            self.callback(message, "process")

    def warning(self, message):
        if message:
            self.callback(f"WARNING: {message}", "process")

    def error(self, message):
        if message:
            self.callback(f"ERROR: {message}", "process")

