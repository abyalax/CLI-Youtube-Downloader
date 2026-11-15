@echo off
REM Build script for YouTube Downloader with Nuitka
REM This script handles the memory issue with yt-dlp extractors

echo Building YouTube Downloader with Nuitka...

uv run python -m nuitka ^
  --mode=onefile ^
  --windows-console-mode=force ^
  --output-filename=youtube-downloader.exe ^
  --nofollow-import-to=yt_dlp.extractor.lazy_extractors ^
  --include-package=yt_dlp ^
  --include-package=yt_dlp.extractor ^
  --include-package-data=yt_dlp ^
  ./src/youtube_downloader/cli.py

echo Build complete!
