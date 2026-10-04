from dataclasses import dataclass, field
from typing import List
from .album import Album

@dataclass
class Artist:
    name: str
    albums: List[Album] = field(default_factory=list)
    
    @property
    def total_size(self) -> int:
        return sum(track.size for album in self.albums for track in album.tracks)
    
    @property
    def selected_state(self) -> str:
        if not self.albums:
            return "UNCHECKED"
            
        states = set(a.selected_state for a in self.albums)
        
        if states == {"UNCHECKED"}:
            return "UNCHECKED"
        if states == {"CHECKED"}:
            return "CHECKED"
        return "PARTIAL"