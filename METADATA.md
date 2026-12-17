# Music Metadata Extraction & Enrichment

This feature provides comprehensive music metadata extraction and enrichment for YouTube downloads, integrating with multiple music databases and services.

## Features

- **Comprehensive Metadata Extraction**: Extracts title, artist, album, genre, release date, credits, and more
- **Multiple Data Sources**: YouTube, MusicBrainz, Discogs, Spotify, Last.fm, Wikidata, AcoustID
- **Audio Fingerprinting**: Uses AcoustID/Chromaprint for track identification
- **Technical Properties**: Extracts codec, bitrate, sample rate, BPM, musical key, loudness
- **Provenance Tracking**: Records the source of each metadata field
- **Conflict Resolution**: Intelligent resolution when sources disagree
- **Status Indicators**: Each field shows found/not_found/ambiguous/unavailable status
- **Metadata Embedding**: Automatically embeds metadata, lyrics, and cover art into audio files using Mutagen
- **Independent of Download**: Can extract metadata without downloading media
- **JSON Export**: Save complete metadata as structured JSON

## Installation

Mutagen is now included as a core dependency for metadata embedding.

For additional metadata providers, install optional dependencies:

```bash
# Install metadata providers (MusicBrainz, Discogs, Spotify)
pip install -e ".[metadata]"

# Install audio analysis tools (Chromaprint, librosa for BPM/key detection)
pip install -e ".[metadata-audio]"
```

## Usage

### Default Behavior (All Features Enabled)

**All features are enabled by default:**

```bash
python -m youtube_downloader --link "https://youtu.be/xxxxx"
```

This will:
1. Download the audio file
2. Extract metadata from YouTube
3. Enrich metadata from available providers
4. Embed metadata, lyrics, and cover art into the audio file
5. Save metadata as JSON file
6. Download lyrics as .lrc file
7. Download cover art as .jpg file

### Disable Specific Features

To disable specific features:

```bash
# Disable metadata extraction entirely
python -m youtube_downloader --link "https://youtu.be/xxxxx" --no-metadata

# Disable metadata JSON saving (keep extraction and embedding)
python -m youtube_downloader --link "https://youtu.be/xxxxx" --no-save-metadata

# Disable metadata embedding (keep extraction and JSON saving)
python -m youtube_downloader --link "https://youtu.be/xxxxx" --no-embed-metadata

# Disable lyrics
python -m youtube_downloader --link "https://youtu.be/xxxxx" --no-lyrics

# Disable cover art
python -m youtube_downloader --link "https://youtu.be/xxxxx" --no-cover
```

### Metadata-Only Mode

Extract metadata without downloading media:

```bash
python -m youtube_downloader --link "https://youtu.be/xxxxx" --metadata-only
```

This will:
1. Extract metadata from YouTube
2. Enrich metadata from available providers
3. Save metadata as JSON file
4. **Not** download any media
5. **Not** embed metadata (no audio file to embed into)

### Select Specific Providers

Use only specific metadata providers:

```bash
python -m youtube_downloader --link "https://youtu.be/xxxxx" --metadata-providers youtube musicbrainz discogs
```

Available providers:
- `youtube` - YouTube metadata (always available)
- `musicbrainz` - MusicBrainz database
- `discogs` - Discogs database
- `spotify` - Spotify (requires API credentials)
- `lastfm` - Last.fm (requires API key)
- `wikidata` - Wikidata
- `acoustid` - AcoustID audio fingerprinting (requires audio file)
- `audio_properties` - Technical audio properties (requires audio file)

### Interactive Mode

Use metadata extraction in interactive mode:

```bash
python -m youtube_downloader --interactive
```

**All metadata features are enabled by default in interactive mode.** You can control metadata settings using commands:

- `/metadata on|off` - Enable or disable metadata extraction
- `/embed on|off` - Enable or disable metadata embedding into audio files
- `/save-metadata on|off` - Enable or disable saving metadata as JSON
- `/providers [list]` - Set specific metadata providers (space-separated) or view current settings
- `/providers` - View current metadata settings without changing

Example interactive session:
```
URL (or command): /metadata
Metadata extraction: enabled
URL (or command): /metadata off
Metadata extraction disabled
URL (or command): /save-metadata
Metadata JSON saving: enabled
URL (or command): /save-metadata off
Metadata JSON saving disabled
URL (or command): /providers youtube musicbrainz
Metadata providers: youtube, musicbrainz
URL (or command): /providers
Metadata extraction: disabled
Metadata embedding: enabled
Metadata JSON saving: disabled
Metadata providers: youtube, musicbrainz
```

## API Keys

Some providers require API keys:

### Spotify

Set environment variables or pass via configuration:

```python
import os

os.environ["SPOTIPY_CLIENT_ID"] = "your_client_id"
os.environ["SPOTIPY_CLIENT_SECRET"] = "your_client_secret"
```

Or provide via code:

```python
from youtube_downloader.metadata import MetadataEnricher

enricher = MetadataEnricher(
    api_keys={"spotify": {"client_id": "your_client_id", "client_secret": "your_client_secret"}}
)
```

### Last.fm

```python
enricher = MetadataEnricher(api_keys={"lastfm": "your_lastfm_api_key"})
```

### AcoustID

```python
enricher = MetadataEnricher(api_keys={"acoustid": "your_acoustid_api_key"})
```

## Metadata Fields

The following metadata fields are extracted:

### Basic Information
- Title, Artist, Featured Artists, Band

### Album Information
- Album, Album Artist, Track Number, Total Tracks, Disc Number, Total Discs

### Release Information
- Release Date, Release Year, Original Release Date, Original Release Year

### Genre and Style
- Genre, Style, Mood

### Credits
- Composer, Lyricist, Producer, Arranger, Engineer

### Label and Catalog
- Record Label, Catalog Number, Barcode, ISRC, UPC

### Channel Information
- Channel, Channel ID, Uploader, Uploader ID

### Descriptions and Tags
- Description, Tags, Categories

### Identifiers
- Video ID, MusicBrainz IDs, Discogs IDs, Spotify IDs, Last.fm ID, Wikidata ID, AcoustID

### Technical Audio Properties
- Duration, Codec, Bitrate, Sample Rate, Channels, BPM, Musical Key, Loudness, ReplayGain

### Additional Information
- Explicit, Live, Instrumental, Acoustic

## Metadata Embedding

Metadata is automatically embedded into audio files using Mutagen. The following formats are supported:

### Supported Formats
- **MP3**: ID3 tags (TIT2, TPE1, TALB, TCOM, etc.)
- **M4A/MP4**: MP4 tags (©nam, ©ART, ©alb, etc.)
- **FLAC**: Vorbis comments (TITLE, ARTIST, ALBUM, etc.)
- **OGG/Opus**: Vorbis comments

### Embedded Information
- Basic metadata (title, artist, album, genre, year, track/disc numbers)
- Credits (composer, lyricist)
- Lyrics (from .lrc file if available)
- Cover art (from .jpg file if available)
- ISRC and other identifiers

### Limitations
- Video files (e.g., .mp4 video-only) do not support metadata embedding
- Some formats may not support all fields
- Embedding requires the audio file to be downloaded first

## JSON Format

Metadata is saved as JSON with the following structure:

```json
{
  "title": {
    "value": "Song Title",
    "status": "found",
    "source": "youtube",
    "confidence": 1.0,
    "timestamp": "2024-01-01T00:00:00"
  },
  "artist": {
    "value": "Artist Name",
    "status": "found",
    "source": "musicbrainz",
    "confidence": 1.0,
    "timestamp": "2024-01-01T00:00:00"
  },
  ...
  "enrichment_sources_attempted": ["youtube", "musicbrainz", "discogs"],
  "enrichment_timestamp": "2024-01-01T00:00:00"
}
```

## Programmatic Usage

```python
from youtube_downloader.metadata import MetadataEnricher, TrackMetadata

# Initialize enricher
enricher = MetadataEnricher(
    provider_priority=["youtube", "musicbrainz", "discogs"],
    api_keys={"spotify": {"client_id": "...", "client_secret": "..."}, "lastfm": "..."},
)

# Extract metadata
metadata = enricher.extract_metadata(
    url="https://youtu.be/xxxxx",
    audio_file=Path("song.mp3"),  # Optional, for audio-dependent providers
)

# Save to JSON
enricher.save_metadata_json(metadata, Path("metadata.json"))

# Generate report
report = enricher.generate_report(metadata)
print(report)

# Get summary
summary = metadata.get_summary()
print(f"Found: {summary['found_count']}, Not Found: {summary['not_found_count']}")
```

## Integration with Existing Features

The metadata extraction integrates seamlessly with existing features:

- **Lyrics**: Works alongside lyrics retrieval without conflicts
- **Cover Art**: Can use enriched metadata for better cover art matching
- **Download Modes**: Works with audio, video, video-only, and lyrics-only modes
- **Interactive Mode**: Fully supported in interactive queue mode
- **Resume**: Metadata extraction respects resume settings

## Error Handling

The metadata extraction is designed to be resilient:

- Provider failures don't break the overall process
- Missing libraries are handled gracefully (warnings logged)
- Network errors are caught and logged
- Rate limiting is enforced for providers that require it
- Metadata extraction failures don't affect media downloads

## Performance Considerations

- YouTube-only extraction is fast (no external API calls)
- External providers add latency (1-2 seconds per provider)
- Audio fingerprinting (AcoustID) requires additional processing time
- Audio analysis (BPM/key detection with librosa) can be slow for long tracks
- Consider using `--metadata-providers` to limit providers for faster processing

## Limitations

- Some providers require API keys (Spotify, Last.fm, AcoustID)
- Audio-dependent providers require the audio file to be downloaded first
- BPM/key detection requires librosa (optional dependency)
- Rate limits may affect provider availability
- Not all fields are available from all sources
- Metadata quality depends on source accuracy

## Future Enhancements

Potential future improvements:

- Apple Music/iTunes integration
- Shazam-like audio recognition
- Metadata caching to reduce API calls
- Configurable conflict resolution strategies
- Metadata validation and normalization
- Support for additional music databases
- Batch metadata extraction from files
