import os
import json
import shutil
from PyQt6.QtCore import QThread, pyqtSignal
from .metadata import parse_metadata
from models.track import Track

SUPPORTED_EXTENSIONS = {
    '.FLAC', '.WAV', '.AIFF', '.AIF', '.APE', '.TTA', '.WV', '.DSF',
    '.MP3', '.M4A', '.AAC', '.OGG', '.OPUS', '.WMA', '.MPC'
}

# Define the global artwork cache path
CACHE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '.cache', 'artwork'))

class LibraryScanner(QThread):
    scan_started = pyqtSignal()
    track_found = pyqtSignal(Track)
    library_loaded = pyqtSignal(list)
    scan_progress = pyqtSignal(int, int)
    scan_finished = pyqtSignal()
    scan_error = pyqtSignal(str)

    def __init__(self, source_path: str, parent=None):
        super().__init__(parent)
        self.source_path = source_path
        self.cache_path = os.path.join(source_path, '.musync_cache.json')
        self._is_cancelled = False

    def cancel(self):
        self._is_cancelled = True

    def run(self):
        self.scan_started.emit()
        try:
            # 1. Lightning-fast enumeration of all current files on disk
            current_files = set()
            for root, _, files in os.walk(self.source_path):
                if self._is_cancelled:
                    return
                for file in files:
                    ext = os.path.splitext(file)[1].upper()
                    if ext in SUPPORTED_EXTENSIONS:
                        current_files.add(os.path.join(root, file))
            
            # 2. Check cache to separate existing tracks from new/deleted ones
            cached_tracks = []
            cached_paths = set()
            total_cached_previously = 0
            
            if os.path.exists(self.cache_path):
                with open(self.cache_path, 'r', encoding='utf-8') as f:
                    cached_data = json.load(f)
                    total_cached_previously = len(cached_data)
                    for track in cached_data:
                        path = track.get('source_path', '')
                        # Only keep cached tracks that still physically exist
                        if path in current_files:
                            cached_tracks.append(track)
                            cached_paths.add(path)

            new_files = list(current_files - cached_paths)
            deleted_count = total_cached_previously - len(cached_tracks)
            
            # 3. Parse metadata ONLY for newly added files
            new_tracks = []
            for idx, file_path in enumerate(new_files):
                if self._is_cancelled:
                    return
                    
                track = parse_metadata(file_path, self.source_path)
                if track:
                    new_tracks.append(track.__dict__)
                    
                if idx % 25 == 0 or idx == len(new_files) - 1:
                    self.scan_progress.emit(idx + 1, len(new_files))

            # 4. Merge old and new, then evaluate if the cache file needs updating
            final_tracks = cached_tracks + new_tracks
            cache_needs_update = bool(new_files) or (deleted_count > 0)

            if cache_needs_update and not self._is_cancelled:
                with open(self.cache_path, 'w', encoding='utf-8') as f:
                    json.dump(final_tracks, f)
                    
                # Wipe the artwork cache only if items were genuinely deleted
                if deleted_count > 0 and os.path.exists(CACHE_DIR):
                    shutil.rmtree(CACHE_DIR, ignore_errors=True)
                    os.makedirs(CACHE_DIR, exist_ok=True)

            self.library_loaded.emit(final_tracks)
            self.scan_finished.emit()

        except Exception as e:
            self.scan_error.emit(str(e))