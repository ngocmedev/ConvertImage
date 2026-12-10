"""
backend/tests/test_math.py
Kiểm thử đơn vị (pytest) xác minh các phép chuyển đổi màu thủ công, histogram, thống kê,
phân đoạn RGB/HSV (gồm trường hợp Hue quay vòng & giảm 40% độ sáng),
loại trừ alpha=0 và các chỉ số đánh giá.
"""

import math
import numpy as np
import pytest

from backend.core.converters import (
    hsv_to_rgb_scalar,
    inspect_pixel_detailed,
    rgb_to_cmy_scalar,
    rgb_to_cmyk_array,
    rgb_to_cmyk_scalar,
    rgb_to_hsv_array,
    rgb_to_hsv_scalar,
    rgb_to_luma_scalar,
)
from backend.core.histogram import compute_histograms
from backend.core.analytics import analyze_all_spaces, compute_channel_stats
from backend.core.segmentation import is_hue_in_range, segment_hsv, segment_rgb
from backend.core.evaluation import (
    compute_cross_iou,
    compute_ground_truth_metrics,
    compute_isolated_noise_ratio,
)


def test_pure_red_conversions():
    """Kiểm tra chuyển đổi màu đỏ thuần (255, 0, 0) sang CMYK và HSV."""
    cmyk = rgb_to_cmyk_scalar(255, 0, 0)
    assert cmyk["c"] == pytest.approx(0.0, abs=1e-4)
    assert cmyk["m"] == pytest.approx(1.0, abs=1e-4)
    assert cmyk["y"] == pytest.approx(1.0, abs=1e-4)
    assert cmyk["k"] == pytest.approx(0.0, abs=1e-4)

    hsv = rgb_to_hsv_scalar(255, 0, 0)
    assert hsv["h"] == pytest.approx(0.0, abs=1e-4)
    assert hsv["s"] == pytest.approx(1.0, abs=1e-4)
    assert hsv["v"] == pytest.approx(1.0, abs=1e-4)


def test_pure_black_no_div_by_zero():
    """Kiểm tra trường hợp biên màu đen thuần (K = 1) không chia cho 0 và không sinh NaN."""
    cmyk = rgb_to_cmyk_scalar(0, 0, 0)
    assert not any(math.isnan(v) for v in cmyk.values())
    assert (cmyk["c"], cmyk["m"], cmyk["y"], cmyk["k"]) == (0.0, 0.0, 0.0, 1.0)

    hsv = rgb_to_hsv_scalar(0, 0, 0)
    assert (hsv["h"], hsv["s"], hsv["v"]) == (0.0, 0.0, 0.0)

    # Kiểm tra luôn phiên bản xử lý mảng
    z = np.zeros((2, 2), dtype=np.uint8)
    c, m, y, k, _ = rgb_to_cmyk_array(z, z, z)
    assert not np.isnan(c).any()
    assert np.all(k == 1.0)


def test_negative_modulo_hue_255_0_128():
    """Kiểm tra nhánh Hue có hiệu (G' - B') âm vẫn chuẩn hóa đúng vào [0°, 360°)."""
    hsv = rgb_to_hsv_scalar(255, 0, 128)
    assert 0.0 <= hsv["h"] < 360.0
    assert hsv["h"] == pytest.approx(329.88, abs=0.25)

    r = np.array([[255]], dtype=np.uint8)
    g = np.array([[0]], dtype=np.uint8)
    b = np.array([[128]], dtype=np.uint8)
    h, s, v = rgb_to_hsv_array(r, g, b)
    assert h[0, 0] == pytest.approx(329.88, abs=0.25)


def test_hsv_rgb_roundtrip_and_luma():
    """Kiểm tra chuyển đổi khứ hồi RGB -> HSV -> RGB và các giá trị biên Luma, CMY."""
    assert rgb_to_luma_scalar(255, 255, 255) == 255
    assert rgb_to_luma_scalar(0, 0, 0) == 0
    assert rgb_to_cmy_scalar(255, 255, 255) == {"c": 0.0, "m": 0.0, "y": 0.0}

    for r, g, b in [(255, 0, 0), (0, 255, 0), (0, 0, 255), (42, 137, 219), (190, 55, 92)]:
        hsv = rgb_to_hsv_scalar(r, g, b)
        back = hsv_to_rgb_scalar(hsv["h"], hsv["s"], hsv["v"])
        assert abs(back["r"] - r) <= 1
        assert abs(back["g"] - g) <= 1
        assert abs(back["b"] - b) <= 1


def test_inspect_pixel_detailed_formula_steps():
    """Kiểm tra hàm soi chi tiết điểm ảnh trả đúng mã Hex, nhánh Hue và cờ biên đen CMYK."""
    info = inspect_pixel_detailed(225, 32, 38)
    assert info["hex"] == "#E12026"
    assert info["hsv"]["hue_branch"] == "Cmax == R'"
    assert info["cmyk"]["is_black_edge"] is False


def test_transparent_pixels_excluded_from_histogram_and_stats():
    """Xác minh các pixel trong suốt (alpha = 0) bị loại trừ hoàn toàn khỏi Histogram và thống kê."""
    rgba = np.array(
        [
            [[255, 0, 0, 255], [255, 0, 0, 255]],
            [[0, 0, 0, 0], [0, 0, 0, 0]],
        ],
        dtype=np.uint8,
    )
    hist = compute_histograms(rgba)
    assert hist["validPixels"] == 2
    assert hist["transparentPixels"] == 2
    assert hist["rgb"]["r"][255] == 2
    assert hist["rgb"]["r"][0] == 0

    analysis = analyze_all_spaces(hist)
    assert analysis["stats"]["rgb"]["r"]["mean"] == 255.0
    assert analysis["stats"]["rgb"]["r"]["stdDev"] == 0.0
    assert analysis["stats"]["rgb"]["r"]["entropy"] == 0.0


def test_channel_stats_cdf_median_and_entropy():
    """Xác minh tính Min, Max, Mean, Median (CDF), StdDev và Shannon Entropy từ mảng bin."""
    bins = [0] * 256
    bins[100] = 50
    bins[200] = 50
    st = compute_channel_stats(bins, 100)
    assert st["min"] == 100
    assert st["max"] == 200
    assert st["mean"] == 150.0
    assert st["median"] == 100
    assert st["stdDev"] == 50.0
    assert st["entropy"] == pytest.approx(1.0, abs=1e-4)


def test_circular_hue_wrap_around_red():
    """Kiểm tra phân đoạn HSV với dải Hue vòng tròn qua mốc 0°/360° (vùng màu đỏ)."""
    assert is_hue_in_range(355, 345, 15) is True
    assert is_hue_in_range(5, 345, 15) is True
    assert is_hue_in_range(180, 345, 15) is False

    p355 = hsv_to_rgb_scalar(355, 0.9, 0.9)
    p5 = hsv_to_rgb_scalar(5, 0.9, 0.9)
    p120 = hsv_to_rgb_scalar(120, 0.9, 0.9)
    rgba = np.array(
        [[[p355["r"], p355["g"], p355["b"], 255],
          [p5["r"], p5["g"], p5["b"], 255],
          [p120["r"], p120["g"], p120["b"], 255]]],
        dtype=np.uint8,
    )
    res = segment_hsv(rgba, {"hMin": 345, "hMax": 15, "sMin": 50, "sMax": 100, "vMin": 50, "vMax": 100})
    assert list(res["mask"][0]) == [255, 255, 0]


def test_brightness_drop_40_percent_hsv_vs_rgb():
    """Chứng minh khi giảm 40% độ sáng, RGB mất đối tượng còn HSV vẫn giữ nguyên nhờ tách kênh V."""
    normal = np.full((10, 10, 4), [220, 30, 35, 255], dtype=np.uint8)
    darker = np.full((10, 10, 4), [int(220 * 0.6), int(30 * 0.6), int(35 * 0.6), 255], dtype=np.uint8)

    rgb_bounds = {"rMin": 180, "rMax": 255, "gMin": 0, "gMax": 70, "bMin": 0, "bMax": 75}
    hsv_bounds = {"hMin": 345, "hMax": 15, "sMin": 45, "sMax": 100, "vMin": 25, "vMax": 100}

    assert segment_rgb(normal, rgb_bounds)["fgCount"] == 100
    assert segment_rgb(darker, rgb_bounds)["fgCount"] == 0
    assert segment_hsv(normal, hsv_bounds)["fgCount"] == 100
    assert segment_hsv(darker, hsv_bounds)["fgCount"] == 100


def test_evaluation_metrics():
    """Kiểm tra Cross-IoU, GT IoU, Dice, Precision, Recall và tỉ lệ nhiễu rời rạc 8 hướng."""
    mask_a = np.array([[255, 255, 0], [255, 0, 0], [0, 0, 255]], dtype=np.uint8)
    mask_b = np.array([[255, 255, 0], [255, 255, 0], [0, 0, 0]], dtype=np.uint8)

    cross = compute_cross_iou(mask_a, mask_b)
    assert cross["iou"] == pytest.approx(0.6, abs=1e-3)

    gt = compute_ground_truth_metrics(mask_a, mask_b)
    assert gt["iou"] == pytest.approx(0.6, abs=1e-3)
    assert gt["dice"] == pytest.approx(0.75, abs=1e-3)
    assert gt["precision"] == pytest.approx(0.75, abs=1e-3)
    assert gt["recall"] == pytest.approx(0.75, abs=1e-3)

    noise = compute_isolated_noise_ratio(mask_a)
    assert noise["fgCount"] == 4
    assert noise["isolatedCount"] == 1
    assert noise["ratioPercent"] == 25.0

