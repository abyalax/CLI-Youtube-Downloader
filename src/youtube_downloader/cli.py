#!/usr/bin/env python3
"""
YouTube Media Bulk Downloader
Downloads audio or video from YouTube videos listed in a .txt file
Features: Resume capability, skip duplicates, organized output folders, audio/video/video-only mode selection
"""

import argparse
import os

from youtube_downloader.downloader import YouTubeMediaDownloader
from youtube_downloader.interactive.manager import interactive_mode


def main():
    # Get default Music directory for current user (works cross-platform)
    music_dir = os.path.expanduser("~/Music")

    parser = argparse.ArgumentParser(
        description="Download audio or video from YouTube videos with lyrics and cover art",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
        Examples:
        # Download audio from file (to Music folder by default)
        python main.py links.txt
        python main.py links.txt -o custom_folder

        # Download video from file
        python main.py links.txt --video
        python main.py links.txt --video -o custom_folder

        # Download video only (no audio) from file
        python main.py links.txt --video-only
        python main.py links.txt --video-only -o custom_folder

        # Download single audio link
        python main.py --link "https://youtu.be/xxxxx"
        python main.py --link "https://youtu.be/xxxxx" -o custom_folder

        # Download single video link
        python main.py --link "https://youtu.be/xxxxx" --video

        # Download single video only link (no audio)
        python main.py --link "https://youtu.be/xxxxx" --video-only

        # Download lyrics only (no media)
        python main.py --link "https://youtu.be/xxxxx" --lyrics-only
        python main.py links.txt --lyrics-only

        # Download without lyrics
        python main.py --link "https://youtu.be/xxxxx" --no-lyrics

        # Download without cover art
        python main.py --link "https://youtu.be/xxxxx" --no-cover

        # Prioritize YouTube captions for lyrics
        python main.py --link "https://youtu.be/xxxxx" --lyrics-source youtube lrclib metadata

        # Use Indonesian language for subtitles
        python main.py --link "https://youtu.be/xxxxx" --lyrics-language id

        # Refresh existing lyrics and cover
        python main.py --link "https://youtu.be/xxxxx" --refresh-lyrics --refresh-cover

        # Interactive background queue (paste URLs continuously)
        python main.py --interactive

        # All features (metadata, lyrics, cover art) are enabled by default
        python main.py --link "https://youtu.be/xxxxx"

        # This will:
        # 1. Download audio file
        # 2. Extract and enrich metadata
        # 3. Embed metadata into audio file
        # 4. Save metadata as JSON
        # 5. Download lyrics
        # 6. Download cover art

        # Disable specific features:
        python main.py --link "https://youtu.be/xxxxx" --no-metadata      # Disable metadata extraction
        python main.py --link "https://youtu.be/xxxxx" --no-save-metadata  # Disable JSON saving
        python main.py --link "https://youtu.be/xxxxx" --no-embed-metadata # Disable embedding
        python main.py --link "https://youtu.be/xxxxx" --no-lyrics         # Disable lyrics
        python main.py --link "https://youtu.be/xxxxx" --no-cover          # Disable cover art

        # Extract metadata only (no download, no embedding)
        python main.py --link "https://youtu.be/xxxxx" --metadata-only

        # Use specific metadata providers
        python main.py --link "https://youtu.be/xxxxx" --metadata-providers youtube musicbrainz discogs

        # View failed downloads with error tracebacks
        python main.py --view-failed

        # Clear all failed downloads from log
        python main.py --clear-failed
        """,
    )

    parser.add_argument("links_file", nargs="?", default=None, help="File with YouTube links (one per line)")
    parser.add_argument("-o", "--output", default=music_dir, help="Output directory (default: Music folder)")
    parser.add_argument("--link", default=None, help="Download single YouTube link")
    parser.add_argument("--no-resume", action="store_true", help="Disable resume mode")
    parser.add_argument("--ffmpeg-path", default=None, help="Custom FFmpeg path")
    parser.add_argument("--video", action="store_true", help="Download video instead of audio (default: audio)")
    parser.add_argument(
        "--video-only", action="store_true", help="Download video only without audio (default: disabled)"
    )
    parser.add_argument(
        "--lyrics-only", action="store_true", help="Download lyrics only without media (default: disabled)"
    )
    parser.add_argument(
        "--interactive",
        "--agent",
        action="store_true",
        help="Interactive background queue for URLs and per-link download types",
    )
    parser.add_argument(
        "--view-failed", action="store_true", help="View list of failed downloads with error tracebacks"
    )
    parser.add_argument("--clear-failed", action="store_true", help="Clear all failed downloads from the log")

    # Lyrics and cover art options
    parser.add_argument(
        "--lyrics", action="store_true", default=True, help="Enable lyrics retrieval (default: enabled)"
    )
    parser.add_argument("--no-lyrics", action="store_true", help="Disable lyrics retrieval")
    parser.add_argument(
        "--cover", action="store_true", default=True, help="Enable cover art retrieval (default: enabled)"
    )
    parser.add_argument("--no-cover", action="store_true", help="Disable cover art retrieval")
    parser.add_argument(
        "--lyrics-source",
        nargs="+",
        choices=["lrclib", "youtube", "metadata"],
        help="Lyrics source priority (default: lrclib youtube metadata)",
    )
    parser.add_argument("--lyrics-language", default="en", help="Preferred lyrics/subtitle language (default: en)")
    parser.add_argument("--refresh-lyrics", action="store_true", help="Refresh existing lyrics files")
    parser.add_argument("--refresh-cover", action="store_true", help="Refresh existing cover images")

    # Metadata options
    parser.add_argument(
        "--no-metadata", action="store_true", help="Disable metadata extraction and embedding (default: enabled)"
    )
    parser.add_argument(
        "--metadata-providers",
        nargs="+",
        choices=["youtube", "musicbrainz", "discogs", "spotify", "lastfm", "wikidata", "acoustid", "audio_properties"],
        help="Metadata providers to use (default: youtube musicbrainz discogs spotify lastfm wikidata)",
    )
    parser.add_argument(
        "--no-save-metadata", action="store_true", help="Disable saving metadata as JSON file (default: enabled)"
    )
    parser.add_argument(
        "--no-embed-metadata", action="store_true", help="Disable embedding metadata into audio file (default: enabled)"
    )
    parser.add_argument("--metadata-only", action="store_true", help="Extract metadata only without downloading media")

    args = parser.parse_args()

    # Handle view-failed mode
    if args.view_failed:
        viewer = YouTubeMediaDownloader(
            links_file=None,
            output_dir=args.output,
            resume=not args.no_resume,
            ffmpeg_path=args.ffmpeg_path,
            single_link=None,
            download_video=args.video,
            video_only=args.video_only,
            lyrics_only=args.lyrics_only,
            enable_lyrics=True,
            enable_cover=False,
            lyrics_sources=None,
            lyrics_language=args.lyrics_language,
            refresh_lyrics=False,
            refresh_cover=False,
            enable_metadata=False,
            metadata_providers=None,
            metadata_api_keys=None,
            save_metadata_json=False,  # Disabled for view-failed mode
            embed_metadata=False,
        )
        viewer.view_failed_downloads()
        return

    # Handle clear-failed mode
    if args.clear_failed:
        viewer = YouTubeMediaDownloader(
            links_file=None,
            output_dir=args.output,
            resume=not args.no_resume,
            ffmpeg_path=args.ffmpeg_path,
            single_link=None,
            download_video=args.video,
            video_only=args.video_only,
            lyrics_only=args.lyrics_only,
            enable_lyrics=True,
            enable_cover=False,
            lyrics_sources=None,
            lyrics_language=args.lyrics_language,
            refresh_lyrics=False,
            refresh_cover=False,
            enable_metadata=False,
            metadata_providers=None,
            metadata_api_keys=None,
            save_metadata_json=False,  # Disabled for clear-failed mode
            embed_metadata=False,
        )
        viewer.clear_failed_downloads()
        return

    # Handle lyrics and cover flags
    enable_lyrics = args.lyrics and not args.no_lyrics
    enable_cover = args.cover and not args.no_cover
    lyrics_sources = args.lyrics_source if args.lyrics_source else None

    # Handle metadata flags (enabled by default)
    enable_metadata = not args.no_metadata
    metadata_providers = args.metadata_providers
    save_metadata_json = not args.no_save_metadata or args.metadata_only
    embed_metadata = not args.no_embed_metadata and not args.metadata_only

    # If metadata-only mode, force enable metadata and disable embedding
    if args.metadata_only:
        enable_metadata = True
        save_metadata_json = True
        embed_metadata = False
        # In metadata-only mode, we don't download media
        lyrics_only_mode = True
    else:
        lyrics_only_mode = args.lyrics_only

    if args.interactive:
        interactive_mode(
            output_dir=args.output,
            resume=not args.no_resume,
            ffmpeg_path=args.ffmpeg_path,
            default_mode="lyrics-only"
            if lyrics_only_mode
            else ("video-only" if args.video_only else ("video" if args.video else "audio")),
            enable_lyrics=enable_lyrics,
            enable_cover=enable_cover,
            lyrics_sources=lyrics_sources,
            lyrics_language=args.lyrics_language,
            refresh_lyrics=args.refresh_lyrics,
            refresh_cover=args.refresh_cover,
            enable_metadata=enable_metadata,
            metadata_providers=metadata_providers,
            save_metadata_json=save_metadata_json,
            embed_metadata=embed_metadata,
        )
        return

    # Validate mutually exclusive options
    if args.video_only and not args.video:
        # If --video-only is used, automatically enable --video
        args.video = True

    # If lyrics-only is used, force enable lyrics
    if lyrics_only_mode:
        enable_lyrics = True

    # Validate input
    if args.link:
        # Single link mode - create temporary file
        links_file = None
        single_link = args.link
    elif args.links_file:
        # File mode
        links_file = args.links_file
        single_link = None
    else:
        # No input arguments: start the interactive queue by default.
        interactive_mode(
            output_dir=args.output,
            resume=not args.no_resume,
            ffmpeg_path=args.ffmpeg_path,
            default_mode="lyrics-only"
            if lyrics_only_mode
            else ("video-only" if args.video_only else ("video" if args.video else "audio")),
            enable_lyrics=enable_lyrics,
            enable_cover=enable_cover,
            lyrics_sources=lyrics_sources,
            lyrics_language=args.lyrics_language,
            refresh_lyrics=args.refresh_lyrics,
            refresh_cover=args.refresh_cover,
            enable_metadata=enable_metadata,
            metadata_providers=metadata_providers,
            save_metadata_json=save_metadata_json,
            embed_metadata=embed_metadata,
        )
        return

    downloader = YouTubeMediaDownloader(
        links_file=links_file,
        output_dir=args.output,
        resume=not args.no_resume,
        ffmpeg_path=args.ffmpeg_path,
        single_link=single_link,
        download_video=args.video,
        video_only=args.video_only,
        lyrics_only=lyrics_only_mode,
        enable_lyrics=enable_lyrics,
        enable_cover=enable_cover,
        lyrics_sources=lyrics_sources,
        lyrics_language=args.lyrics_language,
        refresh_lyrics=args.refresh_lyrics,
        refresh_cover=args.refresh_cover,
        enable_metadata=enable_metadata,
        metadata_providers=metadata_providers,
        metadata_api_keys=None,  # Could be read from config file in future
        save_metadata_json=save_metadata_json,
        embed_metadata=embed_metadata,
    )

    downloader.download()


if __name__ == "__main__":
    main()
