"""
analytics.py
Phân tích thống kê từng kênh màu trực tiếp từ các bin của Histogram với độ phức tạp O(K):
Min, Max, Mean, Median (qua CDF), Độ lệch chuẩn (StdDev), Shannon Entropy,
cùng các nhận định tự động về Phơi sáng, Tông màu chủ đạo, Độ tương phản, Ám màu và CMYK TAC.
"""

import math
from typing import Dict, List

from .converters import hsv_to_rgb_scalar


def compute_channel_stats(bins: List[int], total_pixels: int) -> Dict[str, float]:
    """Tính Min, Max, Mean, Median (từ CDF), Độ lệch chuẩn (StdDev) và Shannon Entropy."""
    if not total_pixels or total_pixels <= 0:
        return {
            "min": 0,
            "max": 0,
            "mean": 0.0,
            "median": 0,
            "stdDev": 0.0,
            "entropy": 0.0,
        }

    # Vòng lặp 1 (O(K)): tìm Min, Max và tổng có trọng số để tính giá trị trung bình (Mean)
    min_val = -1
    max_val = 0
    weighted_sum = 0.0

    for k, count in enumerate(bins):
        if count > 0:
            if min_val == -1:
                min_val = k
            max_val = k
            weighted_sum += k * count

    if min_val == -1:
        min_val = 0
    mean = weighted_sum / total_pixels

    # Vòng lặp 2 (O(K)): tính phương sai (StdDev), Shannon Entropy và tìm Trung vị (Median) qua CDF
    variance_sum = 0.0
    entropy = 0.0
    cumulative = 0
    half = total_pixels / 2.0
    median = 0
    median_found = False

    for k, count in enumerate(bins):
        if count == 0:
            continue
        diff = k - mean
        variance_sum += diff * diff * count

        # Công thức Shannon Entropy: E = -Σ p * log2(p) đo độ phong phú thông tin (đơn vị: bit)
        p = count / total_pixels
        entropy -= p * math.log2(p)

        # Cộng dồn tần suất (CDF): tại mức k đầu tiên đạt >= N/2 chính là Trung vị
        cumulative += count
        if not median_found and cumulative >= half:
            median = k
            median_found = True

    std_dev = math.sqrt(variance_sum / total_pixels)

    return {
        "min": min_val,
        "max": max_val,
        "mean": round(mean, 2),
        "median": median,
        "stdDev": round(std_dev, 2),
        "entropy": round(entropy, 4),
    }


def get_hue_color_name(hue_deg: int) -> str:
    """Ánh xạ góc sắc độ Hue (0°..359°) sang tên nhóm màu tiếng Việt tương ứng."""
    h = hue_deg % 360
    if h < 15 or h >= 345:
        return "Đỏ"
    if h < 40:
        return "Cam"
    if h < 68:
        return "Vàng"
    if h < 155:
        return "Xanh lá"
    if h < 195:
        return "Xanh lơ (Cyan)"
    if h < 255:
        return "Xanh dương"
    if h < 295:
        return "Tím"
    return "Hồng / Đỏ tía (Magenta)"


def analyze_all_spaces(hist_data: Dict) -> Dict:
    """Tính các chỉ số thống kê cho RGB, CMY, CMYK, HSV và sinh nhận định tự động."""
    n = hist_data["validPixels"]

    stats = {
        "rgb": {
            "r": compute_channel_stats(hist_data["rgb"]["r"], n),
            "g": compute_channel_stats(hist_data["rgb"]["g"], n),
            "b": compute_channel_stats(hist_data["rgb"]["b"], n),
            "luma": compute_channel_stats(hist_data["rgb"]["luma"], n),
        },
        "cmy": {
            "c": compute_channel_stats(hist_data["cmy"]["c"], n),
            "m": compute_channel_stats(hist_data["cmy"]["m"], n),
            "y": compute_channel_stats(hist_data["cmy"]["y"], n),
        },
        "cmyk": {
            "c": compute_channel_stats(hist_data["cmyk"]["c"], n),
            "m": compute_channel_stats(hist_data["cmyk"]["m"], n),
            "y": compute_channel_stats(hist_data["cmyk"]["y"], n),
            "k": compute_channel_stats(hist_data["cmyk"]["k"], n),
        },
        "hsv": {
            "h": compute_channel_stats(hist_data["hsv"]["h"], n),
            "s": compute_channel_stats(hist_data["hsv"]["s"], n),
            "v": compute_channel_stats(hist_data["hsv"]["v"], n),
        },
    }

    # Đánh giá độ phơi sáng dựa trên kênh V
    v_mean = stats["hsv"]["v"]["mean"]
    dark_count = sum(hist_data["hsv"]["v"][0:21])
    bright_count = sum(hist_data["hsv"]["v"][85:101])
    dark_pct = (dark_count / n * 100.0) if n > 0 else 0.0
    bright_pct = (bright_count / n * 100.0) if n > 0 else 0.0

    exposure_label = "Cân bằng tốt"
    exposure_status = "good"
    if v_mean < 32 or dark_pct > 45:
        exposure_label = "Thiếu sáng (Underexposed)"
        exposure_status = "warn"
    elif v_mean > 78 or bright_pct > 55:
        exposure_label = "Dư sáng (Overexposed)"
        exposure_status = "warn"

    # Tìm tông màu chủ đạo (S >= 15%, V >= 15%) bằng làm mượt vòng tròn cửa sổ 5 độ
    chrom_bins = hist_data["chromaticHue"]
    chrom_total = sum(chrom_bins)
    dominant_hue = None
    if n > 0 and chrom_total > n * 0.01:
        best_h = 0
        best_score = -1
        for h in range(360):
            score = sum(chrom_bins[(h + d) % 360] for d in range(-2, 3))
            if score > best_score:
                best_score = score
                best_h = h
        prev = hsv_to_rgb_scalar(best_h, 0.9, 0.95)
        dominant_hue = {
            "angle": best_h,
            "name": get_hue_color_name(best_h),
            "chromaticPercent": round((chrom_total / n) * 100.0, 1),
            "cssColor": f"rgb({prev['r']}, {prev['g']}, {prev['b']})",
        }

    # Đánh giá độ tương phản từ độ lệch chuẩn của Luma
    luma_std = stats["rgb"]["luma"]["stdDev"]
    contrast_label = "Trung bình"
    if luma_std < 32:
        contrast_label = "Thấp (Ảnh phẳng / mờ)"
    elif luma_std > 65:
        contrast_label = "Cao (Chênh sáng mạnh)"

    # Đánh giá độ ám màu từ giá trị trung bình các kênh RGB
    r_m = stats["rgb"]["r"]["mean"]
    g_m = stats["rgb"]["g"]["mean"]
    b_m = stats["rgb"]["b"]["mean"]
    color_cast = "Trung tính"
    if max(r_m, g_m, b_m) - min(r_m, g_m, b_m) > 22:
        if r_m > b_m + 22 and g_m > b_m + 12:
            color_cast = "Thiên ấm / Ám vàng-đỏ"
        elif b_m > r_m + 20:
            color_cast = "Thiên lạnh / Ám xanh dương"
        elif g_m > r_m + 18 and g_m > b_m + 18:
            color_cast = "Ám xanh lá"
        elif r_m > g_m + 20:
            color_cast = "Thiên đỏ"

    tac_meta = hist_data["tacMeta"]

    return {
        "validPixels": n,
        "transparentPixels": hist_data["transparentPixels"],
        "stats": stats,
        "insights": {
            "exposureLabel": exposure_label,
            "exposureStatus": exposure_status,
            "vMean": round(v_mean, 1),
            "darkPct": round(dark_pct, 1),
            "brightPct": round(bright_pct, 1),
            "dominantHue": dominant_hue,
            "contrastLabel": contrast_label,
            "lumaStd": round(luma_std, 1),
            "lumaEntropy": round(stats["rgb"]["luma"]["entropy"], 2),
            "colorCast": color_cast,
            "tac": {
                **tac_meta,
                "warning": tac_meta["over300Percent"] > 0.5,
            },
        },
    }

