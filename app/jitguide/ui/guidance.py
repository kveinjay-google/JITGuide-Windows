from PySide6.QtWidgets import QWidget
from PySide6.QtGui import QPainter,QColor,QPen,QFont
from PySide6.QtCore import Qt,QRectF

class GuidanceDiagram(QWidget):
    """Clearly labeled operation schematic, not a screenshot of the device."""
    def __init__(self,parent=None):super().__init__(parent);self.labels=[];self.setFixedHeight(78)
    def set_labels(self,labels):self.labels=labels;self.update()
    def paintEvent(self,event):
        painter=QPainter(self);painter.setRenderHint(QPainter.Antialiasing)
        width=(self.width()-44)/3
        for i,label in enumerate(self.labels[:3]):
            x=i*(width+22);rect=QRectF(x,4,width,64)
            painter.setPen(QPen(QColor('#b9d5fa'),1));painter.setBrush(QColor('#f4f8ff'));painter.drawRoundedRect(rect,10,10)
            painter.setPen(QColor('#0058bd'));painter.setFont(QFont('Microsoft YaHei UI',10,QFont.Bold));painter.drawText(rect,Qt.AlignCenter,f'{i+1}  {label}')
            if i<2:painter.drawText(QRectF(x+width,4,22,64),Qt.AlignCenter,'→')
