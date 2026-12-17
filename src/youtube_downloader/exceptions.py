"""
Custom exception hierarchy for YouTube Downloader.

This module defines specific exception types for different error scenarios
in the YouTube downloader application, providing better error handling
and debugging capabilities.
"""

from __future__ import annotations


class YouTubeDownloaderError(Exception):
    """Base exception for all YouTube downloader errors."""


class DownloadError(YouTubeDownloaderError):
    """General download-related errors."""


class VideoExtractionError(DownloadError):
    """Raised when yt-dlp fails to extract video information."""


class FFmpegError(DownloadError):
    """Raised when FFmpeg is not found or fails to process media."""


class LogFileError(YouTubeDownloaderError):
    """Raised when log file operations fail."""


class LinksFileError(YouTubeDownloaderError):
    """Raised when links file operations fail."""


class LyricsRetrievalError(YouTubeDownloaderError):
    """Raised when lyrics retrieval fails."""


class CoverArtError(YouTubeDownloaderError):
    """Raised when cover art retrieval fails."""


class MetadataExtractionError(YouTubeDownloaderError):
    """Raised when metadata extraction or enrichment fails."""


class NetworkError(YouTubeDownloaderError):
    """Raised when network operations fail (HTTP, URL errors)."""


class InputError(YouTubeDownloaderError):
    """Raised when input validation fails."""
