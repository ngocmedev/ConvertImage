"""
image_io.py
Giới hạn nghiêm ngặt phạm vi dùng Pillow:
1. Giải mã bytes ảnh tải lên / đường dẫn tệp thành mảng NumPy RGBA uint8 thô (H, W, 4).
2. Mã hóa mảng NumPy RGBA uint8 thô thành chuỗi PNG Base64 data URI để truyền qua JSON.
"""

import base64
import io
from pathlib import Path
from typing import Union

import numpy as np
from PIL import Image


def decode_image_bytes(data: bytes) -> np.ndarray:
    """Giải mã bytes ảnh JPG/PNG/WebP thành mảng RGBA uint8 thô kích thước (H, W, 4)."""
    with Image.open(io.BytesIO(data)) as img:
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8)


def decode_image_path(path: Union[str, Path]) -> np.ndarray:
    """Đọc và giải mã tệp ảnh trên ổ đĩa thành mảng RGBA uint8 thô kích thước (H, W, 4)."""
    with Image.open(path) as img:
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8)


def encode_rgba_to_base64_png(rgba: np.ndarray) -> str:
    """Mã hóa mảng RGBA uint8 (H, W, 4) thành chuỗi data:image/png;base64,..."""
    img = Image.fromarray(rgba.astype(np.uint8), mode="RGBA")
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"

