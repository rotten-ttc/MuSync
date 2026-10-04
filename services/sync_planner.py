import os
import re
from models.library import Library
from models.sync_plan import SyncPlan, SyncAction
from services.destination_scanner import DestinationState

# Windows reserved names that cannot be used for directories or files
RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", "COM1", "LPT1"}

def sanitize_name(name: str) -> str:
    """Removes illegal characters and handles reserved names for filesystems."""
    if not name:
        return "Unknown"
    
    # Strip illegal characters: \ / : * ? " < > |
    sanitized = re.sub(r'[\\/*?:"<>|]', '_', name)
    sanitized = sanitized.strip(' .')
    
    if sanitized.upper() in RESERVED_NAMES:
        sanitized = f"{sanitized}_"
        
    return sanitized if sanitized else "Unknown"

def generate_destination_path(track) -> str:
    """Generates a safe relative path: Artist/Album/Filename"""
    artist = sanitize_name(track.artist)
    album = sanitize_name(track.album)
    
    # Retain the original filename from the source but sanitize it just in case
    original_filename = os.path.basename(track.source_path)
    filename = sanitize_name(original_filename)
    
    return os.path.join(artist, album, filename)

class SyncPlanner:
    @staticmethod
    def create_plan(library: Library, dest_state: DestinationState) -> SyncPlan:
        """
        Evaluates the current library selection against the destination state
        to produce a deterministic plan of copies, skips, and deletions.
        """
        plan = SyncPlan()
        plan.resulting_free_space = dest_state.free_space
        
        # Track what we expect to exist on the device after the sync
        managed_paths_needed = set()
        
        # 1. Evaluate Additions & Skips
        for track in library.get_all_tracks():
            if not track.selected:
                continue
                
            rel_dest_path = generate_destination_path(track)
            managed_paths_needed.add(rel_dest_path)
            
            # Check if MuSync already manages this file at the destination
            existing_info = dest_state.managed_files.get(rel_dest_path)
            
            if existing_info:
                # File is already on the device. (Deep hash verification happens 
                # inside the execution engine to avoid freezing the UI here).
                action = SyncAction(track, rel_dest_path, "SKIP")
                plan.skips.append(action)
            else:
                # File needs to be copied
                action = SyncAction(track, rel_dest_path, "COPY")
                plan.copies.append(action)
                plan.required_space += track.size
                plan.resulting_free_space -= track.size

        # 2. Evaluate Deletions
        # Any file currently managed by MuSync but no longer in the needed list is marked for deletion.
        for rel_path, info in dest_state.managed_files.items():
            if rel_path not in managed_paths_needed:
                plan.deletions.append(rel_path)
                
                # Estimate space recovered by deletion (using a dummy average if exact size isn't in manifest, 
                # though ideal implementation stores size in manifest.json)
                plan.resulting_free_space += info.get("size", 0) 

        return plan