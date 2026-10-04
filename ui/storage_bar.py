from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QToolTip
from PyQt6.QtGui import QPainter, QColor, QBrush, QPaintEvent
from PyQt6.QtCore import Qt, QRectF
from services.storage import StorageProjection
from utils.formatting import format_size

class StorageBarWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(30)
        self.projection = StorageProjection(0, 0, 0, 0)
        self.setMouseTracking(True)

    def update_projection(self, projection: StorageProjection):
        self.projection = projection
        self.update()  # Trigger a repaint

    def paintEvent(self, event: QPaintEvent):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        total_width = rect.width()
        height = rect.height()

        if self.projection.total_capacity == 0:
            # Draw empty gray bar if no device is selected
            painter.setBrush(QBrush(QColor("#333333")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(0, 0, total_width, height, 4, 4)
            return

        # Calculate widths
        other_w = int((self.projection.other_percent / 100.0) * total_width)
        musync_w = int((self.projection.musync_percent / 100.0) * total_width)
        
        # Ensure free space fills the exact remainder to prevent rounding gaps
        free_w = total_width - other_w - musync_w 

        current_x = 0

        # Draw Other (Yellow/Gold)
        if other_w > 0:
            painter.setBrush(QBrush(QColor("#DAA520")))
            painter.setPen(Qt.PenStyle.NoPen)
            # Only round left corners if it's the start
            painter.drawRoundedRect(current_x, 0, other_w, height, 4, 4)
            current_x += other_w

        # Draw MuSync (Light Blue)
        if musync_w > 0:
            painter.setBrush(QBrush(QColor("#ADD8E6")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRect(current_x, 0, musync_w, height)
            current_x += musync_w

        # Draw Free (Dark Gray)
        if free_w > 0:
            painter.setBrush(QBrush(QColor("#444444")))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(current_x, 0, free_w, height, 4, 4)

    def mouseMoveEvent(self, event):
        """Displays tooltip based on which segment the mouse is hovering over."""
        if self.projection.total_capacity == 0:
            return
            
        x = event.position().x()
        total_width = self.width()
        
        other_w = (self.projection.other_percent / 100.0) * total_width
        musync_w = (self.projection.musync_percent / 100.0) * total_width
        
        if x < other_w:
            text = f"Other: {format_size(self.projection.other_used)} ({self.projection.other_percent:.1f}%)"
        elif x < other_w + musync_w:
            text = f"MuSync: {format_size(self.projection.projected_musync_used)} ({self.projection.musync_percent:.1f}%)"
        else:
            text = f"Free: {format_size(self.projection.projected_free)} ({self.projection.free_percent:.1f}%)"
            
        QToolTip.showText(event.globalPosition().toPoint(), text, self)