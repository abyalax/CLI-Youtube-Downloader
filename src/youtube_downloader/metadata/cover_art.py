"""
Cover art download module.
Retrieves cover images from YouTube thumbnails and metadata.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from pathlib import Path


class CoverArtRetriever:
    """Retrieves cover art for downloaded tracks."""

    def __init__(
        self,
        enable_cover: bool = True,
        timeout: int = 10,
        log_callback=None,
    ):
        """
        Initialize cover art retriever.

        Args:
            enable_cover: Whether to retrieve cover art
            timeout: HTTP request timeout in seconds
            log_callback: Optional callback for logging
        """
        self.enable_cover = enable_cover
        self.timeout = timeout
        self.log_callback = log_callback

    def _log(self, message: str):
        """Log message if callback is available."""
        if self.log_callback:
            self.log_callback(message, "cover")

    def retrieve_cover(
        self,
        video_info: dict,
        output_path: Path,
        refresh: bool = False,
    ) -> bool:
        """
        Retrieve and save cover art.

        Args:
            video_info: yt-dlp video info dict
            output_path: Path to save the cover image (should be .jpg)
            refresh: Whether to overwrite existing cover

        Returns:
            True if successful, False otherwise
        """
        if not self.enable_cover:
            return False

        # Check if cover already exists and refresh is disabled
        if output_path.exists() and not refresh:
            self._log(f"Cover already exists: {output_path.name}")
            return True

        # Try to get thumbnail from video info
        thumbnail_url = self._get_best_thumbnail(video_info)

        if not thumbnail_url:
            self._log("No thumbnail available")
            return False

        # Download the image
        success = self._download_image(thumbnail_url, output_path)

        if success:
            self._log(f"Cover saved: {output_path.name}")

        return success

    def _get_best_thumbnail(self, video_info: dict) -> str | None:
        """
        Get the best available thumbnail from video info.

        Prioritizes higher resolution thumbnails.
        """
        try:
            # Check for thumbnails in video info
            thumbnails = video_info.get("thumbnail")

            if thumbnails:
                # If it's a string, use it directly
                if isinstance(thumbnails, str):
                    return thumbnails

                # If it's a list, get the highest resolution
                if isinstance(thumbnails, list):
                    # Sort by resolution (width * height)
                    sorted_thumbs = sorted(
                        thumbnails,
                        key=lambda x: x.get("width", 0) * x.get("height", 0),
                        reverse=True,
                    )
                    if sorted_thumbs:
                        return sorted_thumbs[0].get("url")

            # Fallback to common thumbnail fields
            for field in ["thumbnail", "thumbnails"]:
                if field in video_info:
                    value = video_info[field]
                    if isinstance(value, str):
                        return value

        except (KeyError, TypeError) as e:
            self._log(f"Error getting thumbnail: {e!s}")

        return None

    def _download_image(self, url: str, output_path: Path) -> bool:
        """
        Download image from URL and save to file.

        Args:
            url: Image URL
            output_path: Path to save the image

        Returns:
            True if successful, False otherwise
        """
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)

            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    image_data = response.read()

                    # Validate that we got some data
                    if len(image_data) < 100:
                        self._log("Downloaded image is too small, likely invalid")
                        return False

                    with open(output_path, "wb") as f:
                        f.write(image_data)

                    return True
                else:
                    self._log(f"HTTP error downloading image: {response.status}")
                    return False

        except urllib.error.HTTPError as e:
            self._log(f"HTTP error downloading cover: {e.code}")
        except urllib.error.URLError as e:
            self._log(f"URL error downloading cover: {e!s}")
        except OSError as e:
            self._log(f"Error downloading cover: {e!s}")

        return False

    def validate_cover(self, output_path: Path) -> bool:
        """
        Validate that a cover image file is valid.

        Args:
            output_path: Path to the cover image

        Returns:
            True if valid, False otherwise
        """
        try:
            if not output_path.exists():
                return False

            # Check file size
            if output_path.stat().st_size < 100:
                return False

            # PIL is optional - if not available, just check file size
            try:
                from PIL import Image

                with Image.open(output_path) as img:
                    img.verify()
            except ImportError:
                pass  # PIL not available, file size check is sufficient

            return True

        except (OSError, RuntimeError) as e:
            self._log(f"Cover validation error: {e!s}")
            return False
