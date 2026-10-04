import os
import json
import shutil
from PyQt6.QtCore import QThread, pyqtSignal
from models.sync_plan import SyncPlan
from services.hasher import calculate_file_hash

class SyncEngine(QThread):
    progress_updated = pyqtSignal(int, int, str)
    result_emitted = pyqtSignal(str, str, str, str)
    sync_finished = pyqtSignal()
    sync_error = pyqtSignal(str)

    def __init__(self, plan: SyncPlan, destination_path: str, parent=None):
        super().__init__(parent)
        self.plan = plan
        self.destination_path = destination_path
        self.musync_dir = os.path.join(destination_path, '.muSync')
        self.manifest_path = os.path.join(self.musync_dir, 'manifest.json')
        self._is_cancelled = False
        
        # 1MB base weight for instant actions (deletions/skips) 
        # so they register on the progress bar without dominating it
        self.BASE_ACTION_WEIGHT = 1024 * 1024

    def cancel(self):
        self._is_cancelled = True

    def _cleanup_empty_dirs(self, path: str):
        if not path or not path.startswith(self.destination_path) or path == self.destination_path:
            return
        try:
            if not os.listdir(path):
                os.rmdir(path)
                self._cleanup_empty_dirs(os.path.dirname(path))
        except OSError:
            pass

    def _copy_with_progress(self, src: str, dst: str, start_weight: int, total_weight: int, msg: str):
        """Copies file in 64KB chunks to emit real-time progress updates."""
        chunk_size = 64 * 1024
        copied = 0
        
        with open(src, 'rb') as fsrc, open(dst, 'wb') as fdst:
            while True:
                if self._is_cancelled:
                    raise InterruptedError("Sync cancelled by user.")
                
                buf = fsrc.read(chunk_size)
                if not buf:
                    break
                
                fdst.write(buf)
                copied += len(buf)
                
                # Report fractional progress up to 1000 per-mille (0.1% increments)
                current_weight = start_weight + copied
                progress_val = int((current_weight / total_weight) * 1000) if total_weight else 1000
                self.progress_updated.emit(progress_val, 1000, msg)
                
        shutil.copystat(src, dst)

    def run(self):
        try:
            os.makedirs(self.musync_dir, exist_ok=True)
            
            manifest = {"version": 1, "managed_files": []}
            if os.path.exists(self.manifest_path):
                try:
                    with open(self.manifest_path, 'r', encoding='utf-8') as f:
                        manifest = json.load(f)
                except json.JSONDecodeError:
                    pass

            managed_files_dict = {item['path']: item for item in manifest.get("managed_files", [])}
            
            # Calculate total progress weight dynamically based on file size
            total_weight = (len(self.plan.deletions) + len(self.plan.skips)) * self.BASE_ACTION_WEIGHT
            total_weight += sum(action.track.size + self.BASE_ACTION_WEIGHT for action in self.plan.copies)
            current_weight = 0

            def emit_minor_progress(message: str):
                nonlocal current_weight
                current_weight += self.BASE_ACTION_WEIGHT
                progress_val = int((current_weight / total_weight) * 1000) if total_weight else 1000
                self.progress_updated.emit(progress_val, 1000, message)

            # 1. Process Deletions
            for rel_path in self.plan.deletions:
                if self._is_cancelled: break
                
                emit_minor_progress(f"Deleting: {os.path.basename(rel_path)}")
                full_path = os.path.join(self.destination_path, rel_path)
                
                try:
                    if os.path.exists(full_path):
                        os.remove(full_path)
                        self._cleanup_empty_dirs(os.path.dirname(full_path))
                    
                    if rel_path in managed_files_dict:
                        del managed_files_dict[rel_path]
                        
                    self.result_emitted.emit(rel_path, "DELETE", "DELETED", "")
                except Exception as e:
                    self.result_emitted.emit(rel_path, "DELETE", "FAILED", str(e))

            # 2. Process Skips
            for action in self.plan.skips:
                if self._is_cancelled: break
                
                emit_minor_progress(f"Skipping: {action.track.title}")
                self.result_emitted.emit(action.track.id, "SKIP", "SKIPPED", "")
                
                managed_files_dict[action.destination_path] = {
                    "path": action.destination_path,
                    "source_id": action.track.id,
                    "size": action.track.size
                }

            # 3. Process Copies
            for action in self.plan.copies:
                if self._is_cancelled: break
                
                full_dest_path = os.path.join(self.destination_path, action.destination_path)
                tmp_dest_path = f"{full_dest_path}.musync_tmp"
                msg = f"Copying: {action.track.title}"
                
                # Advance base weight before jumping into the file data copy
                current_weight += self.BASE_ACTION_WEIGHT
                progress_val = int((current_weight / total_weight) * 1000) if total_weight else 1000
                self.progress_updated.emit(progress_val, 1000, msg)
                
                try:
                    os.makedirs(os.path.dirname(full_dest_path), exist_ok=True)
                    
                    self._copy_with_progress(
                        action.track.source_path, tmp_dest_path, 
                        current_weight, total_weight, msg
                    )
                    
                    # Accumulate full track size once finished
                    current_weight += action.track.size
                    
                    source_hash = calculate_file_hash(action.track.source_path)
                    tmp_hash = calculate_file_hash(tmp_dest_path)
                    
                    if source_hash and tmp_hash and source_hash != tmp_hash:
                        raise ValueError("Hash verification failed during copy.")
                    
                    if os.path.exists(full_dest_path):
                        os.remove(full_dest_path)
                    os.rename(tmp_dest_path, full_dest_path)
                    
                    managed_files_dict[action.destination_path] = {
                        "path": action.destination_path,
                        "source_id": action.track.id,
                        "size": action.track.size,
                        "hash": source_hash
                    }
                    
                    self.result_emitted.emit(action.track.id, "COPY", "COPIED", "")
                except Exception as e:
                    if os.path.exists(tmp_dest_path):
                        os.remove(tmp_dest_path)
                    self.result_emitted.emit(action.track.id, "COPY", "FAILED", str(e))
                    # Still need to increment current_weight to keep overall sync math intact
                    current_weight += action.track.size 

            # 4. Save Final Manifest
            manifest["managed_files"] = list(managed_files_dict.values())
            with open(self.manifest_path, 'w', encoding='utf-8') as f:
                json.dump(manifest, f, indent=2)

            self.sync_finished.emit()
            
        except Exception as e:
            self.sync_error.emit(str(e))