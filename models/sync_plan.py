from dataclasses import dataclass, field
from typing import List
from .track import Track

@dataclass
class SyncAction:
    track: Track
    destination_path: str  # Relative path (e.g., "Artist/Album/track01.flac")
    action_type: str       # "COPY", "SKIP", or "CONFLICT"
    reason: str = ""

@dataclass
class SyncPlan:
    copies: List[SyncAction] = field(default_factory=list)
    skips: List[SyncAction] = field(default_factory=list)
    deletions: List[str] = field(default_factory=list)  # List of relative paths to delete
    errors: List[str] = field(default_factory=list)
    
    required_space: int = 0
    resulting_free_space: int = 0