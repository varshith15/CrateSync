"""Beatport playlist scraper using web scraping."""

import re
import time
import json
from typing import List, Optional, Dict, Any
import requests
from bs4 import BeautifulSoup

from cratesync.models import Track, Playlist


class BeatportScraper:
    """Scrapes Beatport playlists and tracks."""
    
    def __init__(self):
        """Initialize Beatport scraper."""
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
    
    def extract_playlist_id(self, url: str) -> str:
        """
        Extract playlist ID from Beatport URL.
        
        Args:
            url: Beatport playlist URL
        
        Returns:
            Playlist ID or slug
        """
        # Example: https://www.beatport.com/playlist/my-playlist/123456
        match = re.search(r'playlist/([^/]+)/(\d+)', url)
        if match:
            return match.group(2)  # Return the numeric ID
        
        # If no match, return the URL as-is
        return url
    
    def fetch_playlist(self, url: str) -> Playlist:
        """
        Fetch playlist from Beatport.
        
        Note: Beatport's structure may change. This is a best-effort implementation.
        
        Args:
            url: Beatport playlist URL
        
        Returns:
            Playlist object with tracks
        
        Raises:
            Exception: If playlist cannot be fetched
        """
        try:
            print(f"Fetching Beatport playlist: {url}")
            print("Note: Beatport scraping may be unreliable. Consider exporting via Soundiiz if this fails.")
            
            # Fetch the first page with max tracks (100 per page limit)
            # Add pagination params to URL
            separator = '&' if '?' in url else '?'
            paginated_url = f"{url}{separator}page=1&per_page=100"
            
            response = self.session.get(paginated_url, timeout=30)
            response.raise_for_status()
            
            # Parse HTML
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract data from __NEXT_DATA__ script tag
            data = self._extract_next_data(soup)
            
            # Extract playlist name and tracks from the data
            playlist_name = self._extract_playlist_name_from_data(data)
            tracks, total_count = self._extract_tracks_from_data_with_count(data)
            
            if not tracks:
                raise Exception(
                    "Could not extract tracks from Beatport playlist. "
                    "The page structure may have changed. "
                    "Consider using Soundiiz to export the playlist as CSV."
                )
            
            # If there are more tracks, fetch additional pages
            if total_count > len(tracks):
                print(f"Found {total_count} tracks total, fetching remaining pages...")
                additional_tracks = self._fetch_additional_pages_html(url, len(tracks), total_count)
                tracks.extend(additional_tracks)
            
            playlist = Playlist(
                name=playlist_name,
                source="beatport",
                url=url,
                tracks=tracks
            )
            
            print(f"Successfully fetched playlist '{playlist_name}' with {len(tracks)} tracks")
            
            return playlist
        
        except requests.RequestException as e:
            raise Exception(f"Error fetching Beatport playlist: {e}")
        except Exception as e:
            raise Exception(f"Error parsing Beatport playlist: {e}")
    
    def _extract_next_data(self, soup: BeautifulSoup) -> Dict[str, Any]:
        """
        Extract data from __NEXT_DATA__ script tag.
        
        Beatport uses Next.js which embeds data in a script tag with id="__NEXT_DATA__".
        """
        script_tag = soup.find('script', id='__NEXT_DATA__')
        if not script_tag or not script_tag.string:
            raise Exception("Could not find __NEXT_DATA__ script tag")
        
        try:
            data = json.loads(script_tag.string)
            return data
        except json.JSONDecodeError as e:
            raise Exception(f"Could not parse __NEXT_DATA__ JSON: {e}")
    
    def _extract_playlist_name_from_data(self, data: Dict[str, Any]) -> str:
        """Extract playlist name from Next.js data."""
        try:
            queries = data['props']['pageProps']['dehydratedState']['queries']
            
            # Look for the playlist metadata query (without page/per_page params)
            for query in queries:
                query_key = query.get('queryKey', [])
                # Look for a query key like ['catalog-playlist-{id}']
                if len(query_key) == 1 and 'catalog-playlist-' in str(query_key[0]):
                    if 'page=' not in str(query_key[0]):
                        playlist_data = query.get('state', {}).get('data', {})
                        name = playlist_data.get('name')
                        if name:
                            return name
            
            return "Unknown Beatport Playlist"
        except (KeyError, TypeError) as e:
            print(f"Warning: Could not extract playlist name: {e}")
            return "Unknown Beatport Playlist"
    
    def _extract_tracks_from_data_with_count(self, data: Dict[str, Any]) -> tuple[List[Track], int]:
        """
        Extract tracks from Next.js data along with total count.
        
        Returns:
            Tuple of (tracks, total_count)
        """
        tracks, count = self._extract_tracks_and_count(data)
        return tracks, count
    
    def _extract_tracks_and_count(self, data: Dict[str, Any]) -> tuple[List[Track], int]:
        """
        Extract tracks and total count from Next.js data.
        
        The data structure is:
        props.pageProps.dehydratedState.queries[N].state.data.results[]
        where each result contains a 'track' object.
        
        Returns:
            Tuple of (tracks, total_count)
        """
        tracks = []
        total_count = 0
        
        try:
            queries = data['props']['pageProps']['dehydratedState']['queries']
            
            # Look for the query with results (the one with page/per_page params)
            for query in queries:
                query_key = query.get('queryKey', [])
                # Look for a query key with pagination params
                if any('page=' in str(key) for key in query_key):
                    query_data = query.get('state', {}).get('data', {})
                    results = query_data.get('results', [])
                    
                    # Get total count
                    total_count = query_data.get('count', len(results))
                    
                    # Add tracks from this page
                    for result in results:
                        track_data = result.get('track')
                        if track_data:
                            track = self._parse_track_data(track_data)
                            if track:
                                tracks.append(track)
                    
                    break  # Found the page with tracks
            
            return tracks, total_count
        except (KeyError, TypeError) as e:
            print(f"Warning: Could not extract tracks: {e}")
            return [], 0
    
    def _extract_tracks_from_data(self, data: Dict[str, Any]) -> List[Track]:
        """
        Extract tracks from Next.js data (backwards compatibility).
        
        Returns:
            List of tracks
        """
        tracks, _ = self._extract_tracks_and_count(data)
        return tracks
    
    def _fetch_additional_pages_html(self, base_url: str, tracks_fetched: int, total_count: int) -> List[Track]:
        """
        Fetch additional pages of tracks by requesting HTML pages with pagination params.
        
        Beatport limits to 100 tracks per page, so we fetch pages until we have all tracks.
        
        Args:
            base_url: The base playlist URL
            tracks_fetched: Number of tracks already fetched
            total_count: Total number of tracks in playlist
        
        Returns:
            List of tracks from additional pages
        """
        tracks = []
        per_page = 100  # Maximum per page
        current_page = 2  # Start from page 2 (page 1 already fetched)
        
        while tracks_fetched + len(tracks) < total_count:
            try:
                # Calculate how many more tracks we need
                remaining = total_count - tracks_fetched - len(tracks)
                print(f"Fetching page {current_page}... ({len(tracks) + tracks_fetched}/{total_count} tracks)")
                
                # Add pagination params to URL
                separator = '&' if '?' in base_url else '?'
                paginated_url = f"{base_url}{separator}page={current_page}&per_page={per_page}"
                
                response = self.session.get(paginated_url, timeout=30)
                response.raise_for_status()
                
                # Parse HTML
                soup = BeautifulSoup(response.content, 'html.parser')
                
                # Extract data from __NEXT_DATA__ script tag
                data = self._extract_next_data(soup)
                
                # Extract tracks from this page
                page_tracks, _ = self._extract_tracks_and_count(data)
                
                if not page_tracks:
                    print(f"Warning: No tracks found on page {current_page}, stopping pagination")
                    break
                
                tracks.extend(page_tracks)
                
                # Be nice to the server - small delay between requests
                time.sleep(1)
                
                current_page += 1
                
                # Safety check to avoid infinite loops
                if current_page > 20:  # Max 20 pages = 2000 tracks
                    print("Warning: Reached maximum page limit")
                    break
                
            except Exception as e:
                print(f"Warning: Failed to fetch page {current_page}: {e}")
                break
        
        return tracks
    
    def _parse_track_data(self, track_data: Dict[str, Any]) -> Optional[Track]:
        """Parse a single track from JSON data."""
        try:
            # Extract basic info
            title = track_data.get('name')
            if not title:
                return None
            
            # Extract artists
            artists = track_data.get('artists', [])
            artist_names = [a.get('name') for a in artists if a.get('name')]
            artist = ', '.join(artist_names) if artist_names else None
            
            if not artist:
                return None
            
            # Extract mix name (remix info)
            mix_name = track_data.get('mix_name')
            remix_info = mix_name if mix_name and mix_name != 'Original Mix' else None
            
            # Combine title with mix name if it's not the original mix
            if mix_name and mix_name != 'Original Mix':
                title = f"{title} ({mix_name})"
            
            # Extract remixers
            remixers = track_data.get('remixers', [])
            if remixers and not remix_info:
                remixer_names = [r.get('name') for r in remixers if r.get('name')]
                if remixer_names:
                    remix_info = ', '.join(remixer_names)
            
            # Extract metadata
            bpm = track_data.get('bpm')
            if bpm:
                try:
                    bpm = int(bpm)
                except (ValueError, TypeError):
                    bpm = None
            
            # Extract key (can be a dict or string)
            key_data = track_data.get('key')
            key = None
            if isinstance(key_data, dict):
                key = key_data.get('name')
            elif isinstance(key_data, str):
                key = key_data
            
            track = Track(
                title=title,
                artist=artist,
                source="beatport",
                bpm=bpm,
                key=key,
                remix_info=remix_info,
            )
            
            return track
        
        except Exception as e:
            print(f"Error parsing track data: {e}")
            return None
    
    def fetch_track(self, url: str) -> Track:
        """
        Fetch single track from Beatport.
        
        Args:
            url: Beatport track URL
        
        Returns:
            Track object
        
        Raises:
            Exception: If track cannot be fetched
        """
        try:
            print(f"Fetching Beatport track: {url}")
            
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            
            soup = BeautifulSoup(response.content, 'html.parser')
            
            # Extract track info from track page
            title = self._extract_track_title(soup)
            artist = self._extract_track_artist(soup)
            
            if not title or not artist:
                raise Exception("Could not extract track information")
            
            # Try to extract additional metadata
            bpm = self._extract_bpm(soup)
            key = self._extract_key(soup)
            
            track = Track(
                title=title,
                artist=artist,
                source="beatport",
                bpm=bpm,
                key=key,
            )
            
            print(f"Successfully fetched track: {track}")
            
            return track
        
        except Exception as e:
            raise Exception(f"Error fetching Beatport track: {e}")
    
    def _extract_track_title(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract track title from page."""
        selectors = ['h1.track-title', 'h1', '[class*="title"]']
        for selector in selectors:
            elem = soup.select_one(selector)
            if elem:
                return elem.get_text(strip=True)
        return None
    
    def _extract_track_artist(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract track artist from page."""
        selectors = ['.track-artist', '[class*="artist"]', 'a[href*="/artist/"]']
        for selector in selectors:
            elem = soup.select_one(selector)
            if elem:
                return elem.get_text(strip=True)
        return None
    
    def _extract_bpm(self, soup: BeautifulSoup) -> Optional[int]:
        """Extract BPM from page."""
        bpm_elem = soup.select_one('[class*="bpm"]')
        if bpm_elem:
            bpm_text = bpm_elem.get_text(strip=True)
            match = re.search(r'(\d+)', bpm_text)
            if match:
                return int(match.group(1))
        return None
    
    def _extract_key(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract key from page."""
        key_elem = soup.select_one('[class*="key"]')
        if key_elem:
            return key_elem.get_text(strip=True)
        return None
    
    def __repr__(self) -> str:
        """String representation."""
        return "BeatportScraper(web scraping - may be unreliable)"

