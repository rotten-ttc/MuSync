import os
import hashlib
import unicodedata
import re
from PyQt6.QtWidgets import QTreeWidget, QTreeWidgetItem
from PyQt6.QtCore import Qt, pyqtSignal, QSize
from PyQt6.QtGui import QIcon, QPixmap, QImage, QPainter, QPainterPath, QColor
from models.library import Library
from utils.formatting import format_size
from services.artwork import ArtworkExtractor

CACHE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '.cache', 'artwork'))
os.makedirs(CACHE_DIR, exist_ok=True)

class DummyModelObj:
    """Mock model class used to build identically structured items for orphaned files."""
    def __init__(self, **kwargs):
        self.selected = True
        self.__dict__.update(kwargs)

    @property
    def selected_state(self):
        if hasattr(self, 'albums'):
            states = [a.selected_state for a in self.albums]
            if not states: return "UNCHECKED"
            if all(s == "CHECKED" for s in states): return "CHECKED"
            if all(s == "UNCHECKED" for s in states): return "UNCHECKED"
            return "PARTIAL"
        elif hasattr(self, 'tracks'):
            states = [t.selected for t in self.tracks]
            if not states: return "UNCHECKED"
            if all(states): return "CHECKED"
            if not any(states): return "UNCHECKED"
            return "PARTIAL"
        return "CHECKED" if self.selected else "UNCHECKED"

class SortableTreeWidgetItem(QTreeWidgetItem):
    def __lt__(self, other):
        tree = self.treeWidget()
        if not tree:
            return super().__lt__(other)

        column = tree.sortColumn()
        view_mode = getattr(tree, 'view_mode', 'musync')

        obj1 = self.data(0, Qt.ItemDataRole.UserRole)
        obj2 = other.data(0, Qt.ItemDataRole.UserRole)

        header = tree.headerItem()
        if not header:
            return super().__lt__(other)
            
        header_text = header.text(column)

        if header_text == "Size":
            size1 = getattr(obj1, 'total_size', getattr(obj1, 'size', 0)) if obj1 else 0
            size2 = getattr(obj2, 'total_size', getattr(obj2, 'size', 0)) if obj2 else 0
            return size1 < size2
            
        if header_text == "Year":
            year1 = getattr(obj1, 'year', 0) or 0
            year2 = getattr(obj2, 'year', 0) or 0
            return year1 < year2

        if view_mode == "tracks":
            if header_text == "Artist":
                art1 = getattr(obj1, 'artist', '').lower()
                art2 = getattr(obj2, 'artist', '').lower()
                alb1 = getattr(obj1, 'album', '').lower()
                alb2 = getattr(obj2, 'album', '').lower()
                return (art1, alb1) < (art2, alb2)
                
            elif header_text == "Album":
                alb1 = getattr(obj1, 'album', '').lower()
                alb2 = getattr(obj2, 'album', '').lower()
                return alb1 < alb2

        return super().__lt__(other)

class LibraryTree(QTreeWidget):
    selection_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.library = None
        self.view_mode = "musync"
        self.dest_state = None
        self.dest_path = ""
        self._is_updating = False
        self.current_query = ""
        
        self.icon_cache = {}
        self.artwork_loader = ArtworkExtractor(self)
        self.artwork_loader.artwork_extracted.connect(self._on_artwork_extracted)
        
        self.setHeaderLabels(["Artist / Album / Track", "Year", "Format", "Size"])
        self.setSortingEnabled(True)
        self.setIconSize(QSize(40, 40))
        self.setTextElideMode(Qt.TextElideMode.ElideRight)
        
        self.itemChanged.connect(self._on_item_changed)

    def populate(self, library: Library, view_mode: str = "musync", dest_state=None, dest_path: str = ""):
        self.library = library
        self.view_mode = view_mode
        self.dest_state = dest_state
        self.dest_path = dest_path
        
        self.clear()
        self.icon_cache.clear()
        
        if not self.library and view_mode != "unsync":
            return

        self._is_updating = True

        if view_mode in ("full", "musync"):
            self._build_musync_view()
        elif view_mode == "albums":
            self._build_albums_view()
        elif view_mode == "tracks":
            self._build_tracks_view()
        elif view_mode == "unsync":
            self._build_unsync_view()

        for i in range(self.columnCount()):
            self.resizeColumnToContents(i)
            if self.columnWidth(i) > 350:
                self.setColumnWidth(i, 350)
            
        if self.current_query:
            self._apply_filter(self.invisibleRootItem())
            
        self._is_updating = False

    def _show_empty_message(self, text: str):
        item = QTreeWidgetItem(self, [text, "", "", ""])
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        item.setForeground(0, QColor("gray"))

    # --- Search & Filtering ---

    def filter_items(self, query: str):
        self.current_query = self._normalize_text(query)
        self._apply_filter(self.invisibleRootItem())

    def _normalize_text(self, text: str) -> str:
        if not text:
            return ""
        text = ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')
        return re.sub(r'[^\w\s]', '', text).lower()

    def _apply_filter(self, parent_item: QTreeWidgetItem) -> bool:
        if not self.current_query:
            for i in range(parent_item.childCount()):
                child = parent_item.child(i)
                child.setHidden(False)
                self._apply_filter(child)
            return True

        any_child_visible = False
        
        for i in range(parent_item.childCount()):
            child = parent_item.child(i)
            item_text = self._normalize_text(child.text(0))
            matches = self.current_query in item_text
            child_matches = self._apply_filter(child)

            should_show = matches or child_matches
            child.setHidden(not should_show)
            
            if should_show:
                any_child_visible = True
                if matches and not child_matches:
                    self._show_all_children(child)

        return any_child_visible

    def _show_all_children(self, item: QTreeWidgetItem):
        for i in range(item.childCount()):
            child = item.child(i)
            child.setHidden(False)
            self._show_all_children(child)

    # --- Tree Building ---

    def _build_musync_view(self):
        self.setColumnCount(4)
        self.setHeaderLabels(["Artist / Album / Track", "Year", "Format", "Size"])
        for artist in sorted(self.library.artists.values(), key=lambda a: a.name):
            artist_item = SortableTreeWidgetItem(self, [artist.name, "", "", format_size(artist.total_size)])
            artist_item.setData(0, Qt.ItemDataRole.UserRole, artist)
            self._apply_check_state(artist_item, artist.selected_state)
            
            if artist.albums and artist.albums[0].tracks:
                first_track = artist.albums[0].tracks[0]
                self._request_icon(artist_item, artist.name, first_track.source_path, "circle", 32)
            
            for album in sorted(artist.albums, key=lambda a: (a.year or 0, a.title)):
                album_item = SortableTreeWidgetItem(artist_item, [album.title, str(album.year or ""), "", format_size(album.total_size)])
                album_item.setData(0, Qt.ItemDataRole.UserRole, album)
                self._apply_check_state(album_item, album.selected_state)
                
                if album.tracks:
                    self._request_icon(album_item, album.id, album.tracks[0].source_path, "square", 36)
                
                self._add_tracks_to_parent(album_item, album.tracks, apply_icons=False)

    def _build_albums_view(self):
        self.setColumnCount(4)
        self.setHeaderLabels(["Album / Track", "Year", "Format", "Size"])
        for album in sorted(self.library.albums.values(), key=lambda a: (a.artist, a.title)):
            display_name = f"{album.artist} - {album.title}"
            album_item = SortableTreeWidgetItem(self, [display_name, str(album.year or ""), "", format_size(album.total_size)])
            album_item.setData(0, Qt.ItemDataRole.UserRole, album)
            self._apply_check_state(album_item, album.selected_state)
            
            if album.tracks:
                self._request_icon(album_item, album.id, album.tracks[0].source_path, "square", 36)
            
            self._add_tracks_to_parent(album_item, album.tracks, apply_icons=False)

    def _build_tracks_view(self):
        self.setColumnCount(6)
        self.setHeaderLabels(["Track", "Artist", "Album", "Year", "Format", "Size"])
        for track in sorted(self.library.get_all_tracks(), key=lambda t: (t.artist, t.album, t.track_number or 0)):
            track_title = f"{track.track_number:02d}. {track.title}" if track.track_number else track.title
            
            track_item = SortableTreeWidgetItem(self, [
                track_title, 
                track.artist, 
                track.album, 
                str(track.year or ""), 
                track.format, 
                format_size(track.size)
            ])
            
            track_item.setData(0, Qt.ItemDataRole.UserRole, track)
            self._apply_check_state(track_item, "CHECKED" if track.selected else "UNCHECKED")
            self._request_icon(track_item, track.id, track.source_path, "square", 24)

    def _build_unsync_view(self):
        self.setColumnCount(4)
        self.setHeaderLabels(["Artist / Album / Track", "Year", "Format", "Size"])
        
        if not self.dest_state or not self.dest_state.managed_files:
            self._show_empty_message("No destination data configured or scanned yet.")
            return
            
        source_ids = {t.id for t in self.library.get_all_tracks()} if self.library else set()
        orphans = []
        
        for rel_path, info in self.dest_state.managed_files.items():
            if info.get("source_id") not in source_ids:
                orphans.append((rel_path, info))
                
        if not orphans:
            self._show_empty_message("No unsynced tracks found.")
            return
            
        grouped = {}
        for rel_path, info in orphans:
            artist = info.get("artist")
            album = info.get("album")
            title = info.get("title")
            
            if not artist or not album:
                parts = rel_path.replace('\\', '/').split('/')
                if len(parts) >= 3:
                    artist = parts[-3]
                    album = parts[-2]
                    title = parts[-1]
                else:
                    artist = "Unknown Artist"
                    album = "Unknown Album"
                    title = os.path.basename(rel_path)
                    
            if artist not in grouped:
                grouped[artist] = {}
            if album not in grouped[artist]:
                grouped[artist][album] = []
                
            full_path = os.path.join(self.dest_path, rel_path) if self.dest_path else rel_path
            
            track_obj = DummyModelObj(
                title=title,
                artist=artist,
                album=album,
                year=info.get("year"),
                format=info.get("format", ""),
                size=info.get("size", 0),
                track_number=info.get("track_number"),
                source_path=full_path,
                id=info.get("source_id", rel_path)
            )
            grouped[artist][album].append(track_obj)
            
        for artist_name in sorted(grouped.keys()):
            artist_albums_dict = grouped[artist_name]
            
            artist_albums = []
            for album_name, tracks in sorted(artist_albums_dict.items()):
                album_year = tracks[0].year if tracks and tracks[0].year else ""
                album_size = sum(t.size for t in tracks)
                album_obj = DummyModelObj(title=album_name, year=album_year, total_size=album_size, artist=artist_name, tracks=tracks)
                artist_albums.append(album_obj)
                
            artist_size = sum(a.total_size for a in artist_albums)
            artist_obj = DummyModelObj(name=artist_name, total_size=artist_size, albums=artist_albums)
            
            artist_item = SortableTreeWidgetItem(self, [artist_name, "", "", format_size(artist_size)])
            artist_item.setData(0, Qt.ItemDataRole.UserRole, artist_obj)
            self._apply_check_state(artist_item, "CHECKED")
            
            if artist_albums and artist_albums[0].tracks:
                self._request_icon(artist_item, artist_name, artist_albums[0].tracks[0].source_path, "circle", 32)
                
            for album_obj in artist_albums:
                album_item = SortableTreeWidgetItem(artist_item, [album_obj.title, str(album_obj.year), "", format_size(album_obj.total_size)])
                album_item.setData(0, Qt.ItemDataRole.UserRole, album_obj)
                self._apply_check_state(album_item, "CHECKED")
                
                if album_obj.tracks:
                    self._request_icon(album_item, album_obj.title, album_obj.tracks[0].source_path, "square", 36)
                    
                for t in sorted(album_obj.tracks, key=lambda x: x.track_number or 0):
                    track_title = f"{t.track_number:02d}. {t.title}" if t.track_number else t.title
                    track_item = SortableTreeWidgetItem(album_item, [track_title, "", t.format, format_size(t.size)])
                    track_item.setData(0, Qt.ItemDataRole.UserRole, t)
                    self._apply_check_state(track_item, "CHECKED")

    def _add_tracks_to_parent(self, parent_item: QTreeWidgetItem, tracks: list, apply_icons: bool):
        for track in tracks:
            track_title = f"{track.track_number:02d}. {track.title}" if track.track_number else track.title
            track_item = SortableTreeWidgetItem(parent_item, [track_title, "", track.format, format_size(track.size)])
            track_item.setData(0, Qt.ItemDataRole.UserRole, track)
            self._apply_check_state(track_item, "CHECKED" if track.selected else "UNCHECKED")
            
            if apply_icons:
                self._request_icon(track_item, track.id, track.source_path, "square", 24)

    # --- Disk Caching Helpers ---

    def _get_disk_cache_path(self, cache_key: str) -> str:
        safe_name = hashlib.md5(cache_key.encode('utf-8')).hexdigest() + ".png"
        return os.path.join(CACHE_DIR, safe_name)

    # --- Icon Rendering & Extraction ---

    def _request_icon(self, item: QTreeWidgetItem, identifier: str, source_path: str, shape: str, size: int):
        cache_key = f"{identifier}_{shape}_{size}"
        item.setData(0, Qt.ItemDataRole.UserRole + 1, cache_key)

        if cache_key in self.icon_cache:
            item.setIcon(0, self.icon_cache[cache_key])
            return

        disk_path = self._get_disk_cache_path(cache_key)
        if os.path.exists(disk_path):
            icon = QIcon(disk_path)
            self.icon_cache[cache_key] = icon
            item.setIcon(0, icon)
            return

        self.artwork_loader.enqueue(cache_key, source_path)

    def _on_artwork_extracted(self, cache_key: str, image_bytes: bytes):
        if cache_key in self.icon_cache:
            return

        shape = "circle" if "_circle_" in cache_key else "square"
        size = int(cache_key.split("_")[-1])
        icon = QIcon()
        final_pixmap = None

        if image_bytes:
            img = QImage.fromData(image_bytes)
            if not img.isNull():
                pixmap = QPixmap.fromImage(img).scaled(
                    size, size, 
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding, 
                    Qt.TransformationMode.SmoothTransformation
                )
                
                if shape == "circle":
                    final_pixmap = self._create_circular_pixmap(pixmap, size)
                else:
                    crop_rect = pixmap.rect()
                    crop_rect.moveCenter(pixmap.rect().center())
                    final_pixmap = pixmap.copy(crop_rect)
                    
                icon = QIcon(final_pixmap)
                disk_path = self._get_disk_cache_path(cache_key)
                final_pixmap.save(disk_path, "PNG")

        self.icon_cache[cache_key] = icon
        self._apply_icon_to_waiting_items(self.invisibleRootItem(), cache_key, icon)

    def _create_circular_pixmap(self, pixmap: QPixmap, size: int) -> QPixmap:
        target = QPixmap(size, size)
        target.fill(Qt.GlobalColor.transparent)
        
        painter = QPainter(target)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        
        path = QPainterPath()
        path.addEllipse(0, 0, size, size)
        painter.setClipPath(path)
        
        x = (size - pixmap.width()) // 2
        y = (size - pixmap.height()) // 2
        painter.drawPixmap(x, y, pixmap)
        painter.end()
        
        return target

    def _apply_icon_to_waiting_items(self, parent_item: QTreeWidgetItem, cache_key: str, icon: QIcon):
        for i in range(parent_item.childCount()):
            child = parent_item.child(i)
            if child.data(0, Qt.ItemDataRole.UserRole + 1) == cache_key:
                child.setIcon(0, icon)
            self._apply_icon_to_waiting_items(child, cache_key, icon)

    # --- Selection Handling ---

    def _apply_check_state(self, item: QTreeWidgetItem, state: str):
        flags = item.flags() | Qt.ItemFlag.ItemIsUserCheckable
        flags &= ~Qt.ItemFlag.ItemIsAutoTristate
        item.setFlags(flags)

        if state == "CHECKED":
            item.setCheckState(0, Qt.CheckState.Checked)
        elif state == "PARTIAL":
            item.setCheckState(0, Qt.CheckState.PartiallyChecked)
        else:
            item.setCheckState(0, Qt.CheckState.Unchecked)

    def _on_item_changed(self, item: QTreeWidgetItem, column: int):
        if self._is_updating or column != 0:
            return

        is_checked = item.checkState(0) == Qt.CheckState.Checked
        data_obj = item.data(0, Qt.ItemDataRole.UserRole)
        self._cascade_model_selection(data_obj, is_checked)

        self._is_updating = True
        self._refresh_visual_states(self.invisibleRootItem())
        self._is_updating = False
        self.selection_changed.emit()

    def _cascade_model_selection(self, model_obj, is_checked: bool):
        if hasattr(model_obj, 'tracks'):
            for track in model_obj.tracks:
                track.selected = is_checked
        elif hasattr(model_obj, 'albums'):
            for album in model_obj.albums:
                for track in album.tracks:
                    track.selected = is_checked
        else:
            model_obj.selected = is_checked

    def _refresh_visual_states(self, parent_item: QTreeWidgetItem):
        for i in range(parent_item.childCount()):
            child = parent_item.child(i)
            data_obj = child.data(0, Qt.ItemDataRole.UserRole)
            
            if data_obj:
                state = data_obj.selected_state if hasattr(data_obj, 'selected_state') else ("CHECKED" if data_obj.selected else "UNCHECKED")
                if state == "CHECKED":
                    child.setCheckState(0, Qt.CheckState.Checked)
                elif state == "PARTIAL":
                    child.setCheckState(0, Qt.CheckState.PartiallyChecked)
                else:
                    child.setCheckState(0, Qt.CheckState.Unchecked)
                    
            self._refresh_visual_states(child)