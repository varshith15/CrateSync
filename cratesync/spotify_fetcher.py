"""Spotify playlist and track fetcher using SpotAPI (no authentication required)."""

import re
from typing import List, Optional
from cratesync.models import Track, Playlist


class SpotifyFetcher:
    """Fetches Spotify playlists and tracks using SpotAPI (no auth needed)."""
    
    def __init__(self):
        """Initialize Spotify fetcher."""
        # Import SpotAPI here to provide better error messages if not installed
        try:
            from spotapi import PublicPlaylist
            self.PublicPlaylist = PublicPlaylist
        except ImportError as e:
            raise ImportError(
                f"SpotAPI is not installed or missing dependencies. Please install with: pip install spotapi pymongo redis\nError: {e}"
            )
    
    def extract_playlist_id(self, url: str) -> str:
        """
        Extract playlist ID from Spotify URL.
        
        Supports formats:
        - https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M
        - spotify:playlist:37i9dQZF1DXcBWIGoYBM5M
        
        Args:
            url: Spotify playlist URL or URI
        
        Returns:
            Playlist ID
        """
        # Handle spotify: URI format
        if url.startswith("spotify:"):
            parts = url.split(":")
            if len(parts) >= 3 and parts[1] == "playlist":
                return parts[2]
        
        # Handle open.spotify.com URL format
        match = re.search(r'playlist/([a-zA-Z0-9]+)', url)
        if match:
            return match.group(1)
        
        # If no match, assume it's already an ID
        return url
    
    def extract_track_id(self, url: str) -> str:
        """
        Extract track ID from Spotify URL.
        
        Supports formats:
        - https://open.spotify.com/track/6rqhFgbbKwnb9MLmUQDhG6
        - spotify:track:6rqhFgbbKwnb9MLmUQDhG6
        
        Args:
            url: Spotify track URL or URI
        
        Returns:
            Track ID
        """
        # Handle spotify: URI format
        if url.startswith("spotify:"):
            parts = url.split(":")
            if len(parts) >= 3 and parts[1] == "track":
                return parts[2]
        
        # Handle open.spotify.com URL format
        match = re.search(r'track/([a-zA-Z0-9]+)', url)
        if match:
            return match.group(1)
        
        # If no match, assume it's already an ID
        return url
    
    def fetch_playlist(self, url: str) -> Playlist:
        """
        Fetch playlist from Spotify using SpotAPI.
        
        Args:
            url: Spotify playlist URL or ID
        
        Returns:
            Playlist object with tracks
        
        Raises:
            Exception: If playlist cannot be fetched
        """
        try:
            playlist_id = self.extract_playlist_id(url)
            
            print(f"Fetching Spotify playlist: {playlist_id}")
            
            # Create PublicPlaylist instance
            spot_playlist = self.PublicPlaylist(playlist_id)
            
            # Page through the whole playlist. get_playlist_info defaults to
            # limit=25, so fetching once silently truncates anything larger.
            PAGE = 100
            playlist_name = "Unknown Playlist"
            items = []
            total = None
            offset = 0

            while True:
                playlist_data = spot_playlist.get_playlist_info(
                    limit=PAGE, offset=offset
                )

                if not playlist_data or 'data' not in playlist_data:
                    raise Exception(f"Could not fetch playlist {playlist_id}")

                playlist_v2 = playlist_data['data'].get('playlistV2', {})
                if offset == 0:
                    playlist_name = playlist_v2.get('name', 'Unknown Playlist')

                content = playlist_v2.get('content', {})
                page_items = content.get('items', [])
                if total is None:
                    total = content.get('totalCount')

                items.extend(page_items)

                # Stop on a short/empty page, or once the reported total is in.
                if not page_items or len(page_items) < PAGE:
                    break
                if total is not None and len(items) >= total:
                    break
                offset = len(items)

            if not items:
                print(f"Warning: No tracks found in playlist {playlist_id}")
            elif total is not None and len(items) < total:
                print(f"Warning: fetched {len(items)} of {total} tracks")

            # Convert to Track objects
            tracks = []
            for item in items:
                track = self._convert_track(item)
                if track:
                    tracks.append(track)
            
            playlist = Playlist(
                name=playlist_name,
                source="spotify",
                url=url,
                tracks=tracks
            )
            
            print(f"Successfully fetched playlist '{playlist_name}' with {len(tracks)} tracks")
            
            return playlist
        
        except Exception as e:
            raise Exception(f"Error fetching Spotify playlist: {e}")
    
    def fetch_track(self, url: str) -> Track:
        """
        Fetch single track from Spotify using SpotAPI.
        
        Note: This creates a temporary single-track playlist.
        
        Args:
            url: Spotify track URL or ID
        
        Returns:
            Track object
        
        Raises:
            Exception: If track cannot be fetched
        """
        raise NotImplementedError(
            "Single track fetching is not yet implemented with spotapi. "
            "Please use playlist URLs instead."
        )
    
    def _convert_track(self, track_data: dict) -> Optional[Track]:
        """
        Convert SpotAPI track data to Track object.
        
        Args:
            track_data: Raw track data from SpotAPI playlist items
        
        Returns:
            Track object or None if conversion fails
        """
        try:
            # Navigate the nested structure from playlist items
            # Structure: item -> itemV2 -> data (Track)
            item_v2 = track_data.get('itemV2', {})
            track_info = item_v2.get('data', {})
            
            # Skip if not a track (could be episode, etc.)
            if track_info.get('__typename') != 'Track':
                return None
            
            # Extract basic info
            title = track_info.get('name', '')
            
            # Extract artists
            artists_data = track_info.get('artists', {})
            artists_items = artists_data.get('items', [])
            if artists_items:
                artist = artists_items[0].get('profile', {}).get('name', 'Unknown Artist')
            else:
                artist = 'Unknown Artist'
            
            # Extract album
            album_data = track_info.get('albumOfTrack', {})
            album = album_data.get('name', '')
            
            # Extract duration (in milliseconds)
            duration_data = track_info.get('trackDuration', {})
            duration_ms = duration_data.get('totalMilliseconds', 0)
            
            # Extract track URI for source_id
            uri = track_info.get('uri', '')
            source_id = uri if uri else None
            
            if not title or not artist:
                print(f"Warning: Missing title or artist in track data")
                return None
            
            track = Track(
                title=title,
                artist=artist,
                album=album,
                duration_ms=duration_ms,
                source="spotify",
                source_id=source_id,
            )
            
            return track
        
        except Exception as e:
            print(f"Error converting track data: {e}")
            return None
    
    def search_tracks(self, query: str, limit: int = 10) -> List[Track]:
        """
        Search for tracks on Spotify.
        
        Args:
            query: Search query
            limit: Maximum number of results
        
        Returns:
            List of Track objects
        """
        raise NotImplementedError(
            "Track search is not yet implemented with spotapi. "
            "Please use playlist URLs instead."
        )
    
    def __repr__(self) -> str:
        """String representation."""
        return "SpotifyFetcher(using SpotAPI - no auth required)"

