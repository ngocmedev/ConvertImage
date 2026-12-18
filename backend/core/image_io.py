"""
Giới hạn nghiêm ngặt phạm vi dùng Pillow:
1. Giải mã bytes ảnh tải lên / đường dẫn tệp thành mảng NumPy RGBA uint8 thô (H, W, 4).
2. Mã hóa mảng NumPy RGBA uint8 thô thành chuỗi PNG Base64 data URI để truyền qua JSON.
"""

import base64
import io
import math
from pathlib import Path
from typing import Dict, Tuple, Union

import numpy as np
from PIL import Image


def _format_file_size(num_bytes: int) -> str:
    """Định dạng dung lượng tệp sang chuỗi dễ đọc (B / KB / MB)."""
    if num_bytes >= 1024 * 1024:
        return f"{num_bytes / (1024 * 1024):.2f} MB"
    if num_bytes >= 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes} B"


def _describe_bit_depth(mode: str, channels: int) -> Tuple[int, int, str]:
    """Suy ra số bit/kênh, tổng độ sâu bit và nhãn mô tả từ chế độ màu gốc của Pillow."""
    table = {
        "1": (1, 1, "1-bit (Ảnh nhị phân)"),
        "L": (8, 8, "8-bit (Mức xám đơn kênh)"),
        "P": (8, 8, "8-bit (Bảng màu Palette)"),
        "LA": (8, 16, "8-bit/kênh · 16-bit (Xám + Alpha)"),
        "RGB": (8, 24, "8-bit/kênh · 24-bit (RGB)"),
        "RGBA": (8, 32, "8-bit/kênh · 32-bit (RGBA)"),
        "CMYK": (8, 32, "8-bit/kênh · 32-bit (CMYK)"),
        "YCbCr": (8, 24, "8-bit/kênh · 24-bit (YCbCr)"),
        "I;16": (16, 16, "16-bit/kênh (Mức xám 16-bit)"),
        "I;16B": (16, 16, "16-bit/kênh (Mức xám 16-bit)"),
        "I;16L": (16, 16, "16-bit/kênh (Mức xám 16-bit)"),
        "I": (32, 32, "32-bit/kênh (Số nguyên)"),
        "F": (32, 32, "32-bit/kênh (Số thực)"),
    }
    if mode in table:
        return table[mode]
    return 8, 8 * max(1, channels), f"8-bit/kênh · {8 * max(1, channels)}-bit ({mode})"

# Tiếp nhận ảnh & Đọc thông tin kỹ thuật (Metadata)
def _extract_image_meta(img: Image.Image, file_size_bytes: int) -> Dict:
    """Trích xuất thông tin kỹ thuật chi tiết của ảnh gốc (kích thước, độ sâu bit, định dạng, dung lượng, tỉ lệ)."""
    width, height = img.size
    mode = img.mode
    bands = img.getbands()
    channels = len(bands)
    bits_per_ch, total_bits, bit_label = _describe_bit_depth(mode, channels)
    gcd_val = math.gcd(width, height) if width > 0 and height > 0 else 1
    aspect_ratio = f"{width // gcd_val}:{height // gcd_val}"

    dpi_raw = img.info.get("dpi")
    dpi_label = None
    if isinstance(dpi_raw, (tuple, list)) and len(dpi_raw) >= 2:
        dpi_label = f"{int(round(dpi_raw[0]))} × {int(round(dpi_raw[1]))} DPI"

    return {
        "format": (img.format or "UNKNOWN").upper(),
        "mode": mode,
        "bands": list(bands),
        "channels": channels,
        "bitsPerChannel": bits_per_ch,
        "totalBitDepth": total_bits,
        "bitDepthLabel": bit_label,
        "width": width,
        "height": height,
        "totalPixels": width * height,
        "megapixels": round((width * height) / 1_000_000.0, 2),
        "aspectRatio": aspect_ratio,
        "fileSizeBytes": file_size_bytes,
        "fileSizeLabel": _format_file_size(file_size_bytes),
        "hasAlphaChannel": mode in ("RGBA", "LA", "PA") or ("transparency" in img.info),
        "dpi": dpi_label,
    }


def decode_image_bytes_with_meta(data: bytes) -> Tuple[np.ndarray, Dict]:
    """Giải mã bytes ảnh sang mảng RGBA uint8 (H, W, 4) kèm đầy đủ thông tin kỹ thuật của ảnh gốc."""
    with Image.open(io.BytesIO(data)) as img:
        meta = _extract_image_meta(img, len(data))
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8), meta


def decode_image_path_with_meta(path: Union[str, Path]) -> Tuple[np.ndarray, Dict]:
    """Đọc tệp ảnh trên ổ đĩa sang mảng RGBA uint8 (H, W, 4) kèm đầy đủ thông tin kỹ thuật của ảnh gốc."""
    p = Path(path)
    file_size = p.stat().st_size if p.is_file() else 0
    with Image.open(p) as img:
        meta = _extract_image_meta(img, file_size)
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8), meta


def decode_image_bytes(data: bytes) -> np.ndarray:
    """Giải mã bytes ảnh JPG/PNG/WebP thành mảng RGBA uint8 thô kích thước (H, W, 4)."""
    # Đọc luồng bytes từ RAM, ép về đủ 4 kênh RGBA (nếu là JPG thì kênh Alpha tự động = 255)
    with Image.open(io.BytesIO(data)) as img:
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8)


def decode_image_path(path: Union[str, Path]) -> np.ndarray:
    """Đọc và giải mã tệp ảnh trên ổ đĩa thành mảng RGBA uint8 thô kích thước (H, W, 4)."""
    # Mở tệp ảnh từ ổ đĩa và chuẩn hóa thành mảng NumPy 8-bit (0..255)
    with Image.open(path) as img:
        rgba_img = img.convert("RGBA")
        return np.array(rgba_img, dtype=np.uint8)


def encode_rgba_to_base64_png(rgba: np.ndarray) -> str:
    """Mã hóa mảng RGBA uint8 (H, W, 4) thành chuỗi data:image/png;base64,..."""
    # Chuyển ngược mảng NumPy sang đối tượng ảnh Pillow RGBA
    img = Image.fromarray(rgba.astype(np.uint8), mode="RGBA")
    buf = io.BytesIO()
    # Lưu PNG vào bộ nhớ đệm (tắt optimize để nén nhanh phục vụ tương tác thời gian thực)
    img.save(buf, format="PNG", optimize=False)
    # Mã hóa Base64 dạng ASCII để trình duyệt gán trực tiếp vào thuộc tính src của thẻ <img>
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"

