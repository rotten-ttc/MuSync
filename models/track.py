from dataclasses import dataclass
from typing import Optional

@dataclass
class Track:
    id: str
    source_path: str
    artist: str
    album: str
    title: str
    year: Optional[int]
    format: str
    size: int
    duration: int
    track_number: Optional[int]
    disc_number: Optional[int]
    
    # State tracking
    content_hash: Optional[str] = None
    destination_path: Optional[str] = None
    selected: bool = False
    exists_on_destination: bool = False
    managed_by_musync: bool = False