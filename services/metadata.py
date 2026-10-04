import os
import hashlib
from typing import Optional
from mutagen import File as MutagenFile
from models.track import Track

def generate_track_id(source_path: str, root_path: str) -> str:
    """Generates a stable ID based on the relative path to the library root."""
    rel_path = os.path.relpath(source_path, root_path)
    return hashlib.md5(rel_path.encode('utf-8')).hexdigest()

def parse_metadata(file_path: str, root_path: str) -> Optional[Track]:
    """Reads audio metadata and file properties to construct a Track model."""
    try:
        stat = os.stat(file_path)
        size = stat.st_size
        
        # 'easy=True' standardizes keys across different formats (ID3, FLAC, MP4, etc.)
        audio = MutagenFile(file_path, easy=True)
        if audio is None:
            return None
            
        # Extract basic tags with fallbacks
        artist = audio.get('artist', ['Unknown Artist'])[0]
        album = audio.get('album', ['Unknown Album'])[0]
        title = audio.get('title', [os.path.basename(file_path)])[0]
        
        # Extract year safely
        year = None
        date_tag = audio.get('date', audio.get('year', []))
        if date_tag:
            try:
                year = int(str(date_tag[0])[:4])
            except ValueError:
                pass
                
        # Extract track/disc numbers (mutagen often returns these as "1/12")
        track_number = None
        track_tag = audio.get('tracknumber', [])
        if track_tag:
            try:
                track_number = int(str(track_tag[0]).split('/')[0])
            except ValueError:
                pass
                
        disc_number = None
        disc_tag = audio.get('discnumber', [])
        if disc_tag:
            try:
                disc_number = int(str(disc_tag[0]).split('/')[0])
            except ValueError:
                pass

        ext = os.path.splitext(file_path)[1].upper()[1:]
        
        return Track(
            id=generate_track_id(file_path, root_path),
            source_path=file_path,
            artist=artist,
            album=album,
            title=title,
            year=year,
            format=ext,
            size=size,
            duration=int(audio.info.length) if hasattr(audio, 'info') else 0,
            track_number=track_number,
            disc_number=disc_number
        )
    except Exception:
        # Silently skip unreadable files or log them via a dedicated logger
        return None