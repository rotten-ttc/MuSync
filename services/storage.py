from dataclasses import dataclass
from models.sync_plan import SyncPlan
from services.destination_scanner import DestinationState

@dataclass
class StorageProjection:
    total_capacity: int
    other_used: int
    projected_musync_used: int
    projected_free: int

    @property
    def other_percent(self) -> float:
        return (self.other_used / self.total_capacity * 100) if self.total_capacity else 0.0

    @property
    def musync_percent(self) -> float:
        return (self.projected_musync_used / self.total_capacity * 100) if self.total_capacity else 0.0

    @property
    def free_percent(self) -> float:
        return (self.projected_free / self.total_capacity * 100) if self.total_capacity else 0.0

class StorageManager:
    @staticmethod
    def calculate_projection(dest_state: DestinationState, sync_plan: SyncPlan) -> StorageProjection:
        """
        Calculates the projected storage usage by applying the SyncPlan
        to the current DestinationState.
        """
        if dest_state.total_capacity == 0:
            return StorageProjection(0, 0, 0, 0)

        # Start with current MuSync usage
        projected_musync_used = dest_state.musync_used

        # Subtract deletions (using estimated size if precise size isn't in manifest)
        for rel_path in sync_plan.deletions:
            info = dest_state.managed_files.get(rel_path, {})
            projected_musync_used -= info.get("size", 0)

        # Add new copies
        for action in sync_plan.copies:
            projected_musync_used += action.track.size

        # Ensure we don't drop below 0 due to estimation errors
        projected_musync_used = max(0, projected_musync_used)

        # Calculate projected free space
        projected_free = dest_state.total_capacity - dest_state.other_used - projected_musync_used

        return StorageProjection(
            total_capacity=dest_state.total_capacity,
            other_used=dest_state.other_used,
            projected_musync_used=projected_musync_used,
            projected_free=max(0, projected_free)
        )