from dataclasses import dataclass, field
from typing import List, Optional
from .track import Track

@dataclass
class Album:
    id: str
    artist: str
    title: str
    year: Optional[int]
    tracks: List[Track] = field(default_factory=list)
    
    @property
    def total_size(self) -> int:
        return sum(track.size for track in self.tracks)
    
    @property
    def selected_state(self) -> str:
        if not self.tracks:
            return "UNCHECKED"
        
        selected_count = sum(1 for t in self.tracks if t.selected)
        
        if selected_count == 0:
            return "UNCHECKED"
        if selected_count == len(self.tracks):
            return "CHECKED"
        return "PARTIAL"