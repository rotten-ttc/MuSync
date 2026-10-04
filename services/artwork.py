import os
from PyQt6.QtCore import QThread, pyqtSignal
from mutagen import File

class ArtworkExtractor(QThread):
    # Emits: identifier (str), image_bytes (bytes or None)
    artwork_extracted = pyqtSignal(str, bytes)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.queue = []
        self._is_running = True

    def enqueue(self, identifier: str, file_path: str):
        self.queue.append((identifier, file_path))
        if not self.isRunning():
            self.start()

    def stop(self):
        self._is_running = False
        self.quit()
        self.wait()

    def run(self):
        while self.queue and self._is_running:
            identifier, file_path = self.queue.pop(0)
            
            if not os.path.exists(file_path):
                self.artwork_extracted.emit(identifier, b"")
                continue
                
            try:
                audio = File(file_path)
                image_bytes = None
                
                if audio is not None:
                    # FLAC, OGG, etc.
                    if hasattr(audio, 'pictures') and audio.pictures:
                        image_bytes = audio.pictures[0].data
                    # MP3, M4A, etc.
                    elif hasattr(audio, 'tags') and audio.tags:
                        for key in audio.tags:
                            if key.startswith('APIC'):
                                image_bytes = audio.tags[key].data
                                break
                            elif key == 'covr':
                                data = audio.tags[key][0]
                                image_bytes = bytes(data) if not isinstance(data, bytes) else data
                                break
                
                self.artwork_extracted.emit(identifier, image_bytes or b"")
            except Exception:
                self.artwork_extracted.emit(identifier, b"")