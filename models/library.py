from typing import Dict, List
from .artist import Artist
from .album import Album
from .track import Track

class Library:
    def __init__(self):
        self.artists: Dict[str, Artist] = {}
        self.albums: Dict[str, Album] = {}
        self.tracks_by_id: Dict[str, Track] = {}

    def add_track(self, track: Track) -> None:
        self.tracks_by_id[track.id] = track
        
        if track.artist not in self.artists:
            self.artists[track.artist] = Artist(name=track.artist)
        artist = self.artists[track.artist]
        
        album_id = f"{track.artist}::{track.album}" 
        if album_id not in self.albums:
            new_album = Album(id=album_id, artist=track.artist, title=track.album, year=track.year)
            self.albums[album_id] = new_album
            artist.albums.append(new_album)
            
        album = self.albums[album_id]
        album.tracks.append(track)
        album.tracks.sort(key=lambda t: (t.disc_number or 1, t.track_number or 0, t.title))

    def get_all_tracks(self) -> List[Track]:
        return list(self.tracks_by_id.values())
        
    def clear(self) -> None:
        self.artists.clear()
        self.albums.clear()
        self.tracks_by_id.clear()

    def load_from_dict(self, data: List[dict]) -> None:
        """Instantly restores the library from the JSON cache."""
        self.clear()
        for track_data in data:
            # Strip volatile UI state before instantiating the data model
            track_data.pop('selected', None)
            track_data.pop('exists_on_destination', None)
            self.add_track(Track(**track_data))