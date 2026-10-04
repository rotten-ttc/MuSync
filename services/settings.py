import os
import json
from typing import Dict, Any

# Dynamically lock the settings file to the project root directory
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
SETTINGS_FILE = os.path.join(PROJECT_ROOT, "musync_settings.json")

class SettingsManager:
    def __init__(self):
        self.settings_path = SETTINGS_FILE
        self._cache: Dict[str, Any] = self._load()

    def _load(self) -> Dict[str, Any]:
        """Loads settings from disk, providing defaults if missing."""
        if not os.path.exists(self.settings_path):
            return self._default_settings()
            
        try:
            with open(self.settings_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # Merge with defaults in case of schema updates
                defaults = self._default_settings()
                defaults.update(data)
                return defaults
        except (json.JSONDecodeError, OSError):
            return self._default_settings()

    def _default_settings(self) -> Dict[str, Any]:
        return {
            "schema_version": 1,
            "source_path": "",
            "destination_path": "",
            "view_mode": "full",
            "sort_column": "Name",
            "sort_order": "ascending",
            "window_geometry": None
        }

    def save(self):
        """Persists the current cache to disk."""
        try:
            with open(self.settings_path, 'w', encoding='utf-8') as f:
                json.dump(self._cache, f, indent=4)
        except OSError as e:
            print(f"Failed to save settings: {e}")

    def get(self, key: str, default: Any = None) -> Any:
        return self._cache.get(key, default)

    def set(self, key: str, value: Any):
        self._cache[key] = value
        self.save()