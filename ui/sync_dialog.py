from PyQt6.QtWidgets import QDialog, QVBoxLayout, QLabel, QProgressBar, QPushButton, QMessageBox
from PyQt6.QtCore import Qt
from services.sync_engine import SyncEngine
from models.sync_plan import SyncPlan

class SyncDialog(QDialog):
    def __init__(self, plan: SyncPlan, destination_path: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Synchronizing...")
        self.setFixedSize(450, 150)
        self.setWindowFlags(self.windowFlags() & ~Qt.WindowType.WindowCloseButtonHint)
        
        self.plan = plan
        self.destination_path = destination_path
        self.results = {"COPIED": 0, "SKIPPED": 0, "DELETED": 0, "FAILED": 0}
        
        self._setup_ui()
        self._start_sync()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        
        self.lbl_status = QLabel("Starting synchronization...")
        self.lbl_file = QLabel("")
        
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 1000) # Replaced total_actions with per-mille (0-1000)
        
        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.clicked.connect(self._cancel_sync)
        
        layout.addWidget(self.lbl_status)
        layout.addWidget(self.lbl_file)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.btn_cancel, alignment=Qt.AlignmentFlag.AlignRight)

    def _start_sync(self):
        self.engine = SyncEngine(self.plan, self.destination_path)
        self.engine.progress_updated.connect(self._on_progress)
        self.engine.result_emitted.connect(self._on_result)
        self.engine.sync_finished.connect(self._on_finished)
        self.engine.sync_error.connect(self._on_error)
        self.engine.start()

    def _on_progress(self, current: int, total: int, message: str):
        self.progress_bar.setValue(current)
        self.lbl_file.setText(message)

    def _on_result(self, track_id: str, action: str, status: str, message: str):
        if status in self.results:
            self.results[status] += 1

    def _on_finished(self):
        self.btn_cancel.setEnabled(False)
        self.lbl_status.setText("Synchronization complete.")
        self.lbl_file.setText("")
        
        summary = (f"Copied: {self.results['COPIED']} | "
                   f"Skipped: {self.results['SKIPPED']} | "
                   f"Deleted: {self.results['DELETED']} | "
                   f"Failed: {self.results['FAILED']}")
                   
        QMessageBox.information(self, "Sync Complete", summary)
        self.accept()

    def _on_error(self, error_msg: str):
        QMessageBox.critical(self, "Sync Error", f"An error occurred:\n{error_msg}")
        self.reject()

    def _cancel_sync(self):
        self.btn_cancel.setEnabled(False)
        self.lbl_status.setText("Cancelling... finishing current file.")
        self.engine.cancel()