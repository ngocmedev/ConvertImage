"""
histogram.py
Đếm tần suất thủ công theo từng mức (bin) cho RGB, CMY, CMYK và HSV.
Loại bỏ hoàn toàn các pixel trong suốt (alpha == 0).
Không sử dụng cv2.calcHist hay matplotlib.
"""

from typing import Dict, List

import numpy as np

from .converters import (
    rgb_to_cmyk_array,
    rgb_to_hsv_array,
    rgb_to_luma_array,
)


def count_bins(values_1d: np.ndarray, num_bins: int) -> List[int]:
    """Đếm số lần xuất hiện của các giá trị nguyên trong khoảng [0, num_bins - 1]."""
    if values_1d.size == 0:
        return [0] * num_bins
    # Kẹp giá trị về đúng phạm vi chỉ số bin hợp lệ rồi đếm tần suất bằng np.bincount
    clipped = np.clip(values_1d.astype(np.int64), 0, num_bins - 1)
    counts = np.bincount(clipped, minlength=num_bins)
    # Chuyển từ mảng NumPy sang list Python thuần để đóng gói JSON
    return counts[:num_bins].tolist()


def compute_histograms(rgba: np.ndarray) -> Dict:
    """
    Tính histogram tần suất cho RGB (256 mức), CMY (101), CMYK (101) và HSV (H: 360, S/V: 101).
    Các pixel trong suốt (alpha == 0) được bỏ qua.
    """
    # Chỉ giữ lại các pixel hợp lệ có alpha > 0 để tránh nền trong suốt bị tính nhầm là màu đen
    alpha = rgba[:, :, 3]
    valid_mask = alpha > 0
    valid_pixels = int(np.sum(valid_mask))
    total_pixels = int(alpha.size)
    transparent_pixels = total_pixels - valid_pixels

    # Trường hợp ảnh hoàn toàn trong suốt: trả về toàn 0 để tránh chia cho 0
    if valid_pixels == 0:
        return {
            "validPixels": 0,
            "transparentPixels": transparent_pixels,
            "totalPixels": total_pixels,
            "rgb": {"r": [0] * 256, "g": [0] * 256, "b": [0] * 256, "luma": [0] * 256},
            "cmy": {"c": [0] * 101, "m": [0] * 101, "y": [0] * 101},
            "cmyk": {"c": [0] * 101, "m": [0] * 101, "y": [0] * 101, "k": [0] * 101},
            "hsv": {"h": [0] * 360, "s": [0] * 101, "v": [0] * 101},
            "chromaticHue": [0] * 360,
            "tacMeta": {"over300Count": 0, "over300Percent": 0.0, "maxTac": 0.0, "meanTac": 0.0},
        }

    # [Bước 1] Trích xuất mảng 1 chiều chỉ gồm các pixel hợp lệ (alpha > 0) và tính độ sáng Luma
    r = rgba[:, :, 0][valid_mask]
    g = rgba[:, :, 1][valid_mask]
    b = rgba[:, :, 2][valid_mask]
    luma = rgb_to_luma_array(r, g, b)

    # [Bước 2] Tính giá trị CMY theo thang phần trăm 0..100%
    cmy_c = np.rint(((255.0 - r.astype(np.float64)) / 255.0) * 100.0)
    cmy_m = np.rint(((255.0 - g.astype(np.float64)) / 255.0) * 100.0)
    cmy_y = np.rint(((255.0 - b.astype(np.float64)) / 255.0) * 100.0)

    # [Bước 3] Tính CMYK (0..1) và tổng lượng mực TAC (0..400%), đếm số pixel vượt ngưỡng 300%
    ck_c, ck_m, ck_y, ck_k, tac = rgb_to_cmyk_array(r, g, b)
    over_300 = int(np.sum(tac > 300.0))

    # [Bước 4] Tính HSV (H làm tròn xuống 0..359°, S và V làm tròn về 0..100%)
    h, s, v = rgb_to_hsv_array(r, g, b)
    h_bins = np.mod(np.floor(h).astype(np.int64), 360)
    s_bins = np.rint(s * 100.0)
    v_bins = np.rint(v * 100.0)

    # [Bước 5] Lọc riêng pixel thực sự có màu (S >= 15%, V >= 15%) để tìm sắc độ chủ đạo chính xác
    chromatic_mask = (s >= 0.15) & (v >= 0.15)
    chromatic_h = h_bins[chromatic_mask]

    # [Bước 6] Đếm tần suất (bins) cho toàn bộ 4 hệ màu và đóng gói thống kê TAC trả về JSON

    return {
        "validPixels": valid_pixels,
        "transparentPixels": transparent_pixels,
        "totalPixels": total_pixels,
        "rgb": {
            "r": count_bins(r, 256),
            "g": count_bins(g, 256),
            "b": count_bins(b, 256),
            "luma": count_bins(luma, 256),
        },
        "cmy": {
            "c": count_bins(cmy_c, 101),
            "m": count_bins(cmy_m, 101),
            "y": count_bins(cmy_y, 101),
        },
        "cmyk": {
            "c": count_bins(np.rint(ck_c * 100.0), 101),
            "m": count_bins(np.rint(ck_m * 100.0), 101),
            "y": count_bins(np.rint(ck_y * 100.0), 101),
            "k": count_bins(np.rint(ck_k * 100.0), 101),
        },
        "hsv": {
            "h": count_bins(h_bins, 360),
            "s": count_bins(s_bins, 101),
            "v": count_bins(v_bins, 101),
        },
        "chromaticHue": count_bins(chromatic_h, 360),
        "tacMeta": {
            "over300Count": over_300,
            "over300Percent": round((over_300 / valid_pixels) * 100.0, 2),
            "maxTac": round(float(np.max(tac)), 1),
            "meanTac": round(float(np.mean(tac)), 1),
        },
    }

