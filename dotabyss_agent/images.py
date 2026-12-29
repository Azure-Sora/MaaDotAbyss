"""游戏桥、控制接口和可选模型统一使用无损 PNG。内存帧为 BGR uint8。"""
import numpy as np
from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QImageWriter


def decode_png(data: bytes) -> np.ndarray | None:
    image = QImage.fromData(data, "PNG")
    if image.isNull():
        return None
    image = image.convertToFormat(QImage.Format.Format_BGR888)
    h, w = image.height(), image.width()
    # QImage 的每行按四字节对齐。去掉行尾填充，并在 QImage 销毁前复制。
    rows = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine())
    return rows[:, :w * 3].reshape(h, w, 3).copy()


def encode_png(frame: np.ndarray) -> bytes:
    if frame.ndim != 3 or frame.shape[2] != 3 or frame.dtype != np.uint8 or not frame.size:
        raise ValueError("PNG 编码需要非空的 BGR uint8 图像")
    data = np.ascontiguousarray(frame)
    h, w = data.shape[:2]
    image = QImage(data.data, w, h, w * 3, QImage.Format.Format_BGR888)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    writer = QImageWriter(buffer, b"png")
    writer.setCompression(20)
    if not writer.write(image):
        raise RuntimeError(f"PNG 编码失败 · {writer.errorString()}")
    return bytes(buffer.data())
