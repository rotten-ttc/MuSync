import sys
import os

# Ensure the root MuSync directory is in the Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from PyQt6.QtWidgets import QApplication
from ui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    
    # Set global application stylesheet (optional, for dark mode aesthetics)
    app.setStyle("Fusion")
    
    window = MainWindow()
    
    # Wire up the Sync button to the SyncDialog
    def execute_sync():
        plan = window.library_tree.library and getattr(window, 'destination_state', None)
        if not plan:
            return
            
        from services.sync_planner import SyncPlanner
        from ui.sync_dialog import SyncDialog
        from PyQt6.QtWidgets import QMessageBox
        
        current_plan = SyncPlanner.create_plan(window.library, window.destination_state)
        
        # Require confirmation if there are deletions
        if current_plan.deletions:
            msg = f"This operation will delete {len(current_plan.deletions)} items from your destination device. Proceed?"
            reply = QMessageBox.question(window, "Confirm Deletion", msg, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            if reply == QMessageBox.StandardButton.No:
                return

        dialog = SyncDialog(current_plan, window.settings.get("destination_path", ""), window)
        dialog.exec()
        
        # Rescan destination to update the UI post-sync
        window._scan_destination(window.settings.get("destination_path", ""))

    window.btn_sync.clicked.connect(execute_sync)
    
    window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()