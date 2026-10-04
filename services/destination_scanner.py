import os
import json
import shutil
from typing import Dict, Tuple
from dataclasses import dataclass

@dataclass
class DestinationState:
    managed_files: Dict[str, dict]
    total_capacity: int
    used_space: int
    free_space: int
    musync_used: int
    other_used: int

class DestinationScanner:
    def __init__(self, destination_path: str):
        self.destination_path = destination_path
        self.musync_dir = os.path.join(destination_path, '.muSync')
        self.manifest_path = os.path.join(self.musync_dir, 'manifest.json')

    def get_storage_stats(self) -> Tuple[int, int, int]:
        try:
            total, used, free = shutil.disk_usage(self.destination_path)
            return total, used, free
        except FileNotFoundError:
            return 0, 0, 0

    def read_manifest(self) -> Dict[str, dict]:
        if not os.path.exists(self.manifest_path):
            return {}
        try:
            with open(self.manifest_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                return {item['path']: item for item in data.get('managed_files', [])}
        except (json.JSONDecodeError, KeyError):
            return {}

    def write_manifest(self, managed_files: list) -> None:
        """Persists the synchronized state to the destination manifest."""
        os.makedirs(self.musync_dir, exist_ok=True)
        with open(self.manifest_path, 'w', encoding='utf-8') as f:
            json.dump({'managed_files': managed_files}, f, indent=2)

    def scan(self) -> DestinationState:
        total, used, free = self.get_storage_stats()
        managed_files = self.read_manifest()
        
        musync_used = 0
        valid_managed_files = {}
        
        for rel_path, info in managed_files.items():
            full_path = os.path.join(self.destination_path, rel_path)
            if os.path.exists(full_path) and os.path.isfile(full_path):
                valid_managed_files[rel_path] = info
                musync_used += os.path.getsize(full_path)

        other_used = max(0, used - musync_used)

        return DestinationState(
            managed_files=valid_managed_files,
            total_capacity=total,
            used_space=used,
            free_space=free,
            musync_used=musync_used,
            other_used=other_used
        )