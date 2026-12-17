"""
Metadata providers package.

Contains all metadata extraction providers for different
music databases and services.
"""

from .acoustid import AcoustIDProvider
from .audio_properties import AudioPropertiesProvider
from .base import MetadataProvider
from .discogs import DiscogsProvider
from .lastfm import LastFMProvider
from .musicbrainz import MusicBrainzProvider
from .spotify import SpotifyProvider
from .wikidata import WikidataProvider
from .youtube import YouTubeMetadataProvider

__all__ = [
    "AcoustIDProvider",
    "AudioPropertiesProvider",
    "DiscogsProvider",
    "LastFMProvider",
    "MetadataProvider",
    "MusicBrainzProvider",
    "SpotifyProvider",
    "WikidataProvider",
    "YouTubeMetadataProvider",
]
