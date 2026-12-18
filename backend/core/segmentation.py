"""
Phân đoạn theo ngưỡng màu thủ công trong không gian RGB (ngưỡng hình hộp)
và HSV (hỗ trợ vòng tròn Hue quay vòng qua mốc 0°/360°).
Không sử dụng cv2.inRange. Pixel trong suốt (alpha == 0) luôn ánh xạ về 0.
"""

import time
from typing import Dict, Tuple

import numpy as np

from .converters import rgb_to_hsv_array, rgb_to_hsv_scalar, rgb_to_luma_array


def is_hue_in_range(h: float, h_min: float, h_max: float) -> bool:
    """Kiểm tra một giá trị Hue đơn có nằm trong khoảng vòng tròn [h_min, h_max] (hỗ trợ quay vòng qua 0°/360°)."""
    hh = h % 360.0
    lo = h_min % 360.0
    hi = h_max % 360.0
    if lo <= hi:
        return lo <= hh <= hi
    return hh >= lo or hh <= hi


def segment_rgb(rgba: np.ndarray, bounds: Dict[str, int]) -> Dict:
    """
    M_RGB(x, y) = 255 nếu R thuộc [rMin, rMax], G thuộc [gMin, gMax] và B thuộc [bMin, bMax]; ngược lại bằng 0.
    """
    t0 = time.perf_counter()
    r = rgba[:, :, 0]
    g = rgba[:, :, 1]
    b = rgba[:, :, 2]
    valid = rgba[:, :, 3] > 0

    # Kiểm tra đồng thời 3 khoảng [rMin..rMax], [gMin..gMax], [bMin..bMax] (hình hộp 3D) trên pixel hợp lệ
    cond = (
        valid
        & (r >= bounds["rMin"]) & (r <= bounds["rMax"])
        & (g >= bounds["gMin"]) & (g <= bounds["gMax"])
        & (b >= bounds["bMin"]) & (b <= bounds["bMax"])
    )
    mask = np.where(cond, 255, 0).astype(np.uint8)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return {
        "mask": mask,
        "fgCount": int(np.sum(cond)),
        "validCount": int(np.sum(valid)),
        "elapsedMs": elapsed_ms,
    }


def segment_hsv(rgba: np.ndarray, bounds: Dict[str, float]) -> Dict:
    """
    Phân ngưỡng HSV có hỗ trợ Hue quay vòng qua 0°/360° khi hMin > hMax.
    sMin/sMax và vMin/vMax là giá trị phần trăm trong khoảng [0, 100].
    """
    t0 = time.perf_counter()
    r = rgba[:, :, 0]
    g = rgba[:, :, 1]
    b = rgba[:, :, 2]
    valid = rgba[:, :, 3] > 0

    h, s, v = rgb_to_hsv_array(r, g, b)

    h_min = float(bounds["hMin"]) % 360.0
    h_max = float(bounds["hMax"]) % 360.0
    s_lo = float(bounds["sMin"]) / 100.0
    s_hi = float(bounds["sMax"]) / 100.0
    v_lo = float(bounds["vMin"]) / 100.0
    v_hi = float(bounds["vMax"]) / 100.0

    # Xử lý Hue vòng tròn: nếu hMin <= hMax là dải thẳng; nếu hMin > hMax (vùng màu đỏ) thì hợp hai đầu qua 0°/360°
    if h_min <= h_max:
        hue_cond = (h >= h_min) & (h <= h_max)
    else:
        hue_cond = (h >= h_min) | (h <= h_max)

    cond = (
        valid
        & hue_cond
        & (s >= s_lo) & (s <= s_hi)
        & (v >= v_lo) & (v <= v_hi)
    )
    mask = np.where(cond, 255, 0).astype(np.uint8)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return {
        "mask": mask,
        "fgCount": int(np.sum(cond)),
        "validCount": int(np.sum(valid)),
        "elapsedMs": elapsed_ms,
    }

# Tri thức về dải ngưỡng đối tượng
def suggest_thresholds_from_color(
    r: int, g: int, b: int, rgb_tol: int = 48, h_tol: int = 18, s_tol: int = 38, v_tol: int = 45
) -> Dict:
    """Gợi ý bộ ngưỡng RGB và HSV ban đầu tương đương từ một màu mục tiêu vừa chấm."""
    hsv = rgb_to_hsv_scalar(r, g, b)
    hc = int(round(hsv["h"])) % 360
    sp = int(round(hsv["s"] * 100))
    vp = int(round(hsv["v"] * 100))

    return {
        "rgb": {
            "rMin": max(0, r - rgb_tol),
            "rMax": min(255, r + rgb_tol),
            "gMin": max(0, g - rgb_tol),
            "gMax": min(255, g + rgb_tol),
            "bMin": max(0, b - rgb_tol),
            "bMax": min(255, b + rgb_tol),
        },
        "hsv": {
            "hMin": (hc - h_tol) % 360,
            "hMax": (hc + h_tol) % 360,
            "sMin": max(0, sp - s_tol),
            "sMax": min(100, sp + s_tol),
            "vMin": max(0, vp - v_tol),
            "vMax": min(100, vp + v_tol),
        },
    }


def render_segmentation_view(
    rgba: np.ndarray,
    mask: np.ndarray,
    mode: str = "overlay",
    overlay_rgb: Tuple[int, int, int] = (0, 122, 255),
) -> np.ndarray:
    """
    Kết xuất mask phân đoạn thành mảng ảnh RGBA uint8 theo chế độ xem:
    - 'binary': mặt nạ nhị phân đen/trắng
    - 'object': giữ nguyên màu gốc ở vùng chọn, nền chuyển sang màu tối trung tính
    - 'overlay': phủ lớp màu bán trong suốt nổi bật đè lên ảnh gốc
    """
    h, w, _ = rgba.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    valid = rgba[:, :, 3] > 0
    fg = (mask == 255) & valid
    bg = (~fg) & valid

    if mode == "binary":
        out[fg] = [255, 255, 255, 255]
        out[bg] = [0, 0, 0, 255]
        return out

    if mode == "object":
        out[fg] = rgba[fg]
        out[bg] = [24, 24, 28, 255]
        return out

    # Chế độ phủ màu (Overlay): pha bán trong suốt 48% màu nhấn vào vùng chọn và làm dịu nền theo độ sáng Luma
    or_, og, ob = overlay_rgb
    r = rgba[:, :, 0].astype(np.float64)
    g = rgba[:, :, 1].astype(np.float64)
    b = rgba[:, :, 2].astype(np.float64)
    luma = rgb_to_luma_array(rgba[:, :, 0], rgba[:, :, 1], rgba[:, :, 2]).astype(np.float64)

    out_r = np.where(fg, np.rint(r * 0.52 + or_ * 0.48), np.rint(r * 0.35 + luma * 0.45))
    out_g = np.where(fg, np.rint(g * 0.52 + og * 0.48), np.rint(g * 0.35 + luma * 0.45))
    out_b = np.where(fg, np.rint(b * 0.52 + ob * 0.48), np.rint(b * 0.35 + luma * 0.45))

    out[:, :, 0] = np.where(valid, np.clip(out_r, 0, 255), 0).astype(np.uint8)
    out[:, :, 1] = np.where(valid, np.clip(out_g, 0, 255), 0).astype(np.uint8)
    out[:, :, 2] = np.where(valid, np.clip(out_b, 0, 255), 0).astype(np.uint8)
    out[:, :, 3] = rgba[:, :, 3]
    return out

