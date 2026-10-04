import hashlib
import os

def calculate_file_hash(file_path: str, chunk_size: int = 65536) -> str:
    """
    Calculates a SHA-256 content hash for incremental synchronization.
    Reads in 64KB chunks to maintain a low memory footprint.
    """
    if not os.path.exists(file_path):
        return ""
        
    hasher = hashlib.sha256()
    try:
        with open(file_path, 'rb') as f:
            while chunk := f.read(chunk_size):
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception:
        # If the file is locked or unreadable, return an empty string to force a re-copy
        return ""