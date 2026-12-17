"""
Wikidata metadata provider.

Uses Wikidata SPARQL queries to enrich metadata with
structured data from Wikipedia and other sources.
"""

from __future__ import annotations

import time

from youtube_downloader.metadata.models import FieldStatus, TrackMetadata
from youtube_downloader.metadata.providers.base import MetadataProvider


class WikidataProvider(MetadataProvider):
    """Extract metadata from Wikidata."""

    def __init__(self, timeout: int = 10, log_callback=None):
        super().__init__(timeout, log_callback)
        self._rate_limit_delay = 0.5
        self._sparql_endpoint = "https://query.wikidata.org/sparql"

    def get_provider_name(self) -> str:
        return "wikidata"

    def extract_metadata(self, url: str, metadata: TrackMetadata) -> TrackMetadata:
        """
        Extract metadata from Wikidata.

        Args:
            url: YouTube URL (not used directly, we use existing metadata)
            metadata: Existing TrackMetadata object to enrich

        Returns:
            Enriched TrackMetadata object
        """
        self._log("Searching Wikidata for metadata")

        try:
            # Get basic info from existing metadata
            title = metadata.title.value if metadata.title.status == FieldStatus.FOUND else None
            artist = metadata.artist.value if metadata.artist.status == FieldStatus.FOUND else None

            if artist and title:
                self._log(f"Searching Wikidata by artist/title: {artist} - {title}")
                self._search_by_artist_title(artist, title, metadata)
                time.sleep(self._rate_limit_delay)

            self._log("Wikidata metadata extraction complete")

        except Exception as e:
            self._log(f"Error extracting Wikidata metadata: {e}", "error")

        return metadata

    def _search_by_artist_title(self, artist: str, title: str, metadata: TrackMetadata) -> None:
        """Search Wikidata by artist and title using SPARQL."""
        try:
            import urllib.parse
            import urllib.request

            # SPARQL query to find recording by artist and title
            query = f"""
            SELECT ?item ?itemLabel ?artist ?artistLabel ?album ?albumLabel ?genreLabel ?publicationDate
            WHERE {{
              ?item wdt:P31 wd:Q7889;  # instance of: musical work
                    wdt:P86 ?artist;   # composer
                    rdfs:label ?itemLabel.
              ?artist rdfs:label ?artistLabel.
              FILTER(LCASE(?itemLabel) = "{title.lower()}"@en)
              FILTER(LCASE(?artistLabel) = "{artist.lower()}"@en)
              OPTIONAL {{ ?item wdt:P361 ?album. ?album rdfs:label ?albumLabel. }}
              OPTIONAL {{ ?item wdt:P136 ?genre. ?genre rdfs:label ?genreLabel. }}
              OPTIONAL {{ ?item wdt:P577 ?publicationDate. }}
              SERVICE wikibase:label {{ bd:serviceParam wikibase:language "en". }}
            }}
            LIMIT 5
            """

            params = {"query": query, "format": "json"}

            query_string = urllib.parse.urlencode(params)
            url = f"{self._sparql_endpoint}?{query_string}"

            req = urllib.request.Request(url)
            req.add_header("User-Agent", "Mozilla/5.0")
            req.add_header("Accept", "application/sparql-results+json")

            with urllib.request.urlopen(req, timeout=self.timeout) as response:
                if response.status == 200:
                    data = response.read().decode("utf-8")
                    import json

                    result = json.loads(data)

                    if result and "results" in result:
                        bindings = result["results"]["bindings"]
                        if bindings:
                            self._process_binding(bindings[0], metadata)

        except Exception as e:
            self._log(f"Wikidata SPARQL query failed: {e}", "warning")

    def _process_binding(self, binding: dict, metadata: TrackMetadata) -> None:
        """Process a Wikidata SPARQL result binding."""
        # Wikidata ID
        item = binding.get("item")
        if item:
            item_uri = item.get("value", "")
            if item_uri:
                # Extract Q-ID from URI
                import re

                qid_match = re.search(r"(Q\d+)", item_uri)
                if qid_match:
                    metadata.update_field("wikidata_id", qid_match.group(1), self.get_provider_name())

        # Title
        item_label = binding.get("itemLabel")
        if item_label and metadata.title.status != FieldStatus.FOUND:
            title = item_label.get("value", "")
            if title:
                metadata.update_field("title", title, self.get_provider_name())

        # Artist
        artist_label = binding.get("artistLabel")
        if artist_label and metadata.artist.status != FieldStatus.FOUND:
            artist = artist_label.get("value", "")
            if artist:
                metadata.update_field("artist", artist, self.get_provider_name())

        # Album
        album_label = binding.get("albumLabel")
        if album_label and metadata.album.status != FieldStatus.FOUND:
            album = album_label.get("value", "")
            if album:
                metadata.update_field("album", album, self.get_provider_name())

        # Genre
        genre_label = binding.get("genreLabel")
        if genre_label and metadata.genre.status != FieldStatus.FOUND:
            genre = genre_label.get("value", "")
            if genre:
                current_genres = metadata.genre.value if metadata.genre.value else []
                if genre not in current_genres:
                    current_genres.append(genre)
                    metadata.update_field("genre", current_genres, self.get_provider_name())

        # Publication date
        pub_date = binding.get("publicationDate")
        if pub_date and metadata.release_date.status != FieldStatus.FOUND:
            date = pub_date.get("value", "")
            if date:
                metadata.update_field("release_date", date, self.get_provider_name())
                # Extract year
                import re

                year_match = re.match(r"(\d{4})", date)
                if year_match:
                    metadata.update_field("release_year", int(year_match.group(1)), self.get_provider_name())
