import os
from PyQt6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QLineEdit, QLabel, QFileDialog, QMessageBox)
from PyQt6.QtCore import Qt, QByteArray
from models.library import Library
from services.scanner import LibraryScanner
from services.destination_scanner import DestinationScanner, DestinationState
from services.sync_planner import SyncPlanner
from services.storage import StorageManager
from services.settings import SettingsManager
from ui.library_tree import LibraryTree
from ui.storage_bar import StorageBarWidget
from utils.formatting import format_size
from PyQt6.QtGui import QFont, QPixmap

class MainWindow(QMainWindow):
    def _sync_selection_with_destination(self):
        if not self.library or not self.destination_state:
            return

        destination_source_ids = {
            info.get("source_id") 
            for info in self.destination_state.managed_files.values()
        }

        for track in self.library.get_all_tracks():
            if track.id in destination_source_ids:
                track.selected = True
                track.exists_on_destination = True
            else:
                track.selected = False
                track.exists_on_destination = False

        self.library_tree.populate(self.library, self.settings.get("view_mode", "musync"), self.destination_state, self.dest_input.text())
        self._update_sync_plan()
    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("MuSync")
        self.resize(1000, 700)

        self.settings = SettingsManager()
        self.library = Library()
        self.destination_state = DestinationState({}, 0, 0, 0, 0, 0)
        self.scanner = None

        self._setup_ui()
        self._load_settings()

    def _setup_ui(self):
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        layout = QVBoxLayout(central_widget)

        # 0. Header (Logo + App Name)
        header_layout = QVBoxLayout()
        header_layout.setAlignment(Qt.AlignmentFlag.AlignTop)
        
        logo_label = QLabel()
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
        logo_path = os.path.join(project_root, "MuSyncLogo.svg")
        
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path).scaled(
                90, 90, 
                Qt.AspectRatioMode.KeepAspectRatio, 
                Qt.TransformationMode.SmoothTransformation
            )
            logo_label.setPixmap(pixmap)
            
        title = QLabel("MuSync")
        title_font = QFont()
        title_font.setPointSize(18)
        title_font.setBold(True)
        title.setFont(title_font)
        
        header_layout.addWidget(logo_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        header_layout.addWidget(title, alignment=Qt.AlignmentFlag.AlignHCenter)
        layout.addLayout(header_layout)

        # 1. Path Selection Bar
        path_layout = QHBoxLayout()
        self.source_input = QLineEdit()
        self.source_input.setPlaceholderText("Source Library Path...")
        btn_browse_source = QPushButton("Browse")
        btn_browse_source.clicked.connect(self._browse_source)
        
        btn_rescan_source = QPushButton("Rescan")
        btn_rescan_source.clicked.connect(lambda: self._start_scan(self.source_input.text()) if self.source_input.text() else None)
        
        self.dest_input = QLineEdit()
        self.dest_input.setPlaceholderText("Destination Path...")
        btn_browse_dest = QPushButton("Browse")
        btn_browse_dest.clicked.connect(self._browse_dest)
        
        path_layout.addWidget(QLabel("SOURCE"))
        path_layout.addWidget(self.source_input)
        path_layout.addWidget(btn_browse_source)
        path_layout.addWidget(btn_rescan_source) # Added to layout
        path_layout.addWidget(QLabel("DESTINATION"))
        path_layout.addWidget(self.dest_input)
        path_layout.addWidget(btn_browse_dest)
        
        layout.addLayout(path_layout)

        # 2. Controls & View Modes
        controls_layout = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search artist, album or track...")
        
        self.btn_musync = QPushButton("MuSync")
        self.btn_musync.setCheckable(True)
        self.btn_musync.setChecked(True)
        self.btn_albums = QPushButton("Albums")
        self.btn_albums.setCheckable(True)
        self.btn_tracks = QPushButton("Tracks")
        self.btn_tracks.setCheckable(True)
        self.btn_unsync = QPushButton("Unsync")
        self.btn_unsync.setCheckable(True)
        
        self.btn_musync.clicked.connect(lambda: self._switch_view("musync"))
        self.btn_albums.clicked.connect(lambda: self._switch_view("albums"))
        self.btn_tracks.clicked.connect(lambda: self._switch_view("tracks"))
        self.btn_unsync.clicked.connect(lambda: self._switch_view("unsync"))
        
        controls_layout.addWidget(self.search_input)
        controls_layout.addWidget(self.btn_musync)
        controls_layout.addWidget(self.btn_albums)
        controls_layout.addWidget(self.btn_tracks)
        controls_layout.addWidget(self.btn_unsync)
        layout.addLayout(controls_layout)

        # 3. Library Tree & Unsync Legend
        self.unsync_legend = QLabel("ℹ️ <b>Unsync Filter:</b> This view contains all items that currently exist <i>only</i> in the destination. Deselecting them will permanently delete them from your destination device.")
        self.unsync_legend.setWordWrap(True)
        self.unsync_legend.setStyleSheet("padding: 8px; color: #854d0e; background-color: #fef3c7; border: 1px solid #f59e0b; border-radius: 4px;")
        self.unsync_legend.hide()
        layout.addWidget(self.unsync_legend)

        self.library_tree = LibraryTree()
        self.library_tree.selection_changed.connect(self._update_sync_plan)
        self.search_input.textChanged.connect(self.library_tree.filter_items)
        layout.addWidget(self.library_tree)

        # 4. Storage Bar
        self.storage_bar = StorageBarWidget()
        layout.addWidget(self.storage_bar)

        # 5. Status & Action Bar
        status_layout = QHBoxLayout()
        self.lbl_status = QLabel("Ready.")
        self.lbl_summary = QLabel("0 tracks selected")
        self.btn_sync = QPushButton("Sync")
        self.btn_sync.setMinimumWidth(120)
        self.btn_sync.clicked.connect(self._on_sync_clicked)
        
        status_layout.addWidget(self.lbl_status)
        status_layout.addStretch()
        status_layout.addWidget(self.lbl_summary)
        status_layout.addWidget(self.btn_sync)
        layout.addLayout(status_layout)

    def _load_settings(self):
        dest = self.settings.get("destination_path", "")
        if dest:
            self.dest_input.setText(dest)
            self._scan_destination(dest, update_ui=False)
            
        source = self.settings.get("source_path", "")
        if source:
            self.source_input.setText(source)
            self._start_scan(source)
            
        view_mode = self.settings.get("view_mode", "musync")
        self._switch_view(view_mode)

        geom = self.settings.get("window_geometry")
        if geom:
            self.restoreGeometry(QByteArray.fromHex(geom.encode("utf-8")))
            
        state = self.settings.get("window_state")
        if state:
            self.restoreState(QByteArray.fromHex(state.encode("utf-8")))
            
        tree_state = self.settings.get("tree_state")
        if tree_state:
            self.library_tree.header().restoreState(QByteArray.fromHex(tree_state.encode("utf-8")))
            
        sort_col = self.settings.get("sort_column", 0)
        if not isinstance(sort_col, int):
            sort_col = 0
        sort_order = self.settings.get("sort_order", 0)
        if not isinstance(sort_order, int):
            sort_order = 0
            
        self.library_tree.sortByColumn(sort_col, Qt.SortOrder(sort_order))

    def closeEvent(self, event):
        self.settings.set("window_geometry", self.saveGeometry().toHex().data().decode("utf-8"))
        self.settings.set("window_state", self.saveState().toHex().data().decode("utf-8"))
        
        header = self.library_tree.header()
        self.settings.set("tree_state", header.saveState().toHex().data().decode("utf-8"))
        self.settings.set("sort_column", header.sortIndicatorSection())
        self.settings.set("sort_order", header.sortIndicatorOrder().value)
        
        self.settings.set("source_path", self.source_input.text())
        self.settings.set("destination_path", self.dest_input.text())
        
        super().closeEvent(event)

    def _browse_source(self):
        path = QFileDialog.getExistingDirectory(self, "Select Source Directory")
        if path:
            self.source_input.setText(path)
            self.settings.set("source_path", path)
            self._start_scan(path)

    def _browse_dest(self):
        path = QFileDialog.getExistingDirectory(self, "Select Destination Directory")
        if path:
            self.dest_input.setText(path)
            self.settings.set("destination_path", path)
            self._scan_destination(path)

    def _start_scan(self, path: str):
        if self.scanner and self.scanner.isRunning():
            self.scanner.cancel()
            self.scanner.wait()

        self.library.clear()
        self.lbl_status.setText("Scanning library...")
        
        self.scanner = LibraryScanner(path)
        self.scanner.track_found.connect(self.library.add_track)
        self.scanner.library_loaded.connect(self.library.load_from_dict)
        self.scanner.scan_finished.connect(self._on_scan_finished)
        self.scanner.start()

    def _on_scan_finished(self):
        self.lbl_status.setText("Scan complete.")
        
        if self.destination_state.total_capacity > 0:
            self._sync_selection_with_destination()
        else:
            self.library_tree.populate(self.library, self.settings.get("view_mode", "musync"), self.destination_state, self.dest_input.text())
            self._update_sync_plan()

    def _scan_destination(self, path: str, update_ui=True):
        if not os.path.exists(path):
            return
            
        dest_scanner = DestinationScanner(path)
        self.destination_state = dest_scanner.scan()
        
        if update_ui:
            if len(self.library.get_all_tracks()) > 0:
                self._sync_selection_with_destination()
            else:
                self.library_tree.populate(self.library, self.settings.get("view_mode", "musync"), self.destination_state, self.dest_input.text())
                self._update_sync_plan()

    def _switch_view(self, mode: str):
        self.btn_musync.setChecked(mode == "musync")
        self.btn_albums.setChecked(mode == "albums")
        self.btn_tracks.setChecked(mode == "tracks")
        self.btn_unsync.setChecked(mode == "unsync")
        self.unsync_legend.setVisible(mode == "unsync")
        
        self.settings.set("view_mode", mode)
        self.library_tree.populate(self.library, mode, self.destination_state, self.dest_input.text())

    def _update_sync_plan(self):
        plan = SyncPlanner.create_plan(self.library, self.destination_state)
        
        projection = StorageManager.calculate_projection(self.destination_state, plan)
        self.storage_bar.update_projection(projection)
        
        selected_count = sum(1 for t in self.library.get_all_tracks() if t.selected)
        selected_size = sum(t.size for t in self.library.get_all_tracks() if t.selected)
        
        self.lbl_summary.setText(f"{selected_count} tracks selected · {format_size(selected_size)}")
        
        if len(plan.copies) > 0 or len(plan.deletions) > 0:
            self.lbl_status.setText(f"Pending: {len(plan.copies)} copies, {len(plan.deletions)} deletions.")
        else:
            self.lbl_status.setText("No pending changes.")

    def _on_sync_clicked(self):
        # Intercept Sync execution if user is about to delete orphans
        if self.settings.get("view_mode") == "unsync":
            has_deselected = False
            root = self.library_tree.invisibleRootItem()
            
            def check_deselected(item):
                nonlocal has_deselected
                if item.checkState(0) == Qt.CheckState.Unchecked:
                    has_deselected = True
                for i in range(item.childCount()):
                    if has_deselected: return
                    check_deselected(item.child(i))
                    
            check_deselected(root)

            if has_deselected:
                reply = QMessageBox.warning(
                    self,
                    "Confirm Deletion",
                    "You have manually deselected items in the Unsync filter. Because these items only exist on the destination device, continuing with the sync will permanently remove them from the destination.\n\nDo you want to proceed?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                if reply == QMessageBox.StandardButton.No:
                    return

        # TODO: Add Sync Engine Execution Hook Here
        self.lbl_status.setText("Sync initiated...")