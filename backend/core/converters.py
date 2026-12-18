"""
Chuyển đổi không gian màu 100% thuần toán học bằng các phép toán số học cơ bản:
RGB -> Luma (BT.601), CMY, CMYK (kèm TAC%), HSV và HSV -> RGB (để hiển thị kênh Hue).
Không sử dụng cv2.cvtColor, PIL.Image.convert('HSV'/'CMYK') hay skimage.
"""

from typing import Dict, List, Tuple

import numpy as np

# Chuyển đổi 4 hệ màu & Tách kênh
def rgb_to_luma_array(r: np.ndarray, g: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Độ sáng Luma chuẩn ITU-R BT.601: Y = round(0.299R + 0.587G + 0.114B)."""
    # Trọng số 0.587 lớn nhất vì mắt người nhạy cảm nhất với màu xanh lá, kế đến đỏ (0.299) và xanh dương (0.114)
    return np.rint(0.299 * r + 0.587 * g + 0.114 * b).astype(np.uint8)


def rgb_to_cmy_array(r: np.ndarray, g: np.ndarray, b: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Chuyển RGB (0..255) -> CMY (0..1): C = 1 - R', M = 1 - G', Y = 1 - B'."""
    # Ép sang float64 trước khi chia 255 để tránh mất phần thập phân của kiểu uint8
    rn = r.astype(np.float64) / 255.0
    gn = g.astype(np.float64) / 255.0
    bn = b.astype(np.float64) / 255.0
    return 1.0 - rn, 1.0 - gn, 1.0 - bn


def rgb_to_cmyk_array(
    r: np.ndarray, g: np.ndarray, b: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """
    Chuyển RGB (0..255) -> CMYK (0..1) + TAC (0..400%).
    Xử lý an toàn trường hợp K == 1 (màu đen thuần) để tránh chia cho 0.
    """
    rn = r.astype(np.float64) / 255.0
    gn = g.astype(np.float64) / 255.0
    bn = b.astype(np.float64) / 255.0

    # Tìm giá trị lớn nhất tại từng pixel để tách thành phần đen chung K = 1 - max(R', G', B')
    c_max = np.maximum(np.maximum(rn, gn), bn)
    k = 1.0 - c_max
    denom = 1.0 - k

    # Khởi tạo sẵn C, M, Y = 0; các điểm màu đen thuần (K = 1) sẽ tự động giữ nguyên 0
    c = np.zeros_like(rn)
    m = np.zeros_like(gn)
    y = np.zeros_like(bn)

    # Chỉ thực hiện phép chia tại vùng không phải đen thuần (denom > 1e-12) để tránh lỗi chia cho 0 (NaN)
    non_black = denom > 1e-12
    c[non_black] = (1.0 - rn[non_black] - k[non_black]) / denom[non_black]
    m[non_black] = (1.0 - gn[non_black] - k[non_black]) / denom[non_black]
    y[non_black] = (1.0 - bn[non_black] - k[non_black]) / denom[non_black]

    # TAC (Total Area Coverage): tổng lượng mực in của cả 4 bản kẽm (tối đa 400%, cảnh báo nếu > 300%)
    tac = (c + m + y + k) * 100.0
    return c, m, y, k, tac


def rgb_to_hsv_array(
    r: np.ndarray, g: np.ndarray, b: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Chuyển RGB (0..255) -> HSV (H trong [0, 360), S trong [0, 1], V trong [0, 1]).
    Phép toán % 6 trong Python tự động chuẩn hóa số âm về khoảng [0, 6).
    """
    rn = r.astype(np.float64) / 255.0
    gn = g.astype(np.float64) / 255.0
    bn = b.astype(np.float64) / 255.0

    c_max = np.maximum(np.maximum(rn, gn), bn)
    c_min = np.minimum(np.minimum(rn, gn), bn)
    delta = c_max - c_min

    # Độ sáng (Value)
    v = c_max

    # Độ bão hòa (Saturation): bằng 0 nếu điểm ảnh đen thuần (c_max == 0), ngược lại = delta / c_max
    s = np.zeros_like(c_max)
    nz_max = c_max > 1e-12
    s[nz_max] = delta[nz_max] / c_max[nz_max]

    # Sắc độ (Hue): chỉ tính khi delta > 0 (màu xám/trắng/đen có delta == 0 giữ nguyên H = 0°)
    h = np.zeros_like(c_max)
    nz_delta = delta > 1e-12

    # Chia 3 mặt nạ loại trừ lẫn nhau tương ứng với 3 nhánh Cmax == R', G' hoặc B'
    mask_r = nz_delta & (c_max == rn)
    mask_g = nz_delta & (~mask_r) & (c_max == gn)
    mask_b = nz_delta & (~mask_r) & (~mask_g)

    h[mask_r] = 60.0 * (((gn[mask_r] - bn[mask_r]) / delta[mask_r]) % 6.0)
    h[mask_g] = 60.0 * (((bn[mask_g] - rn[mask_g]) / delta[mask_g]) + 2.0)
    h[mask_b] = 60.0 * (((rn[mask_b] - gn[mask_b]) / delta[mask_b]) + 4.0)
    # Chuẩn hóa chắc chắn góc Hue vào đoạn [0°, 360°)
    h = np.mod(h, 360.0)

    return h, s, v


def hsv_to_rgb_array(
    h: np.ndarray, s: np.ndarray, v: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Chuyển HSV (H trong [0, 360), S trong [0, 1], V trong [0, 1]) -> RGB uint8 (0..255).
    Dùng để trực quan hóa bản đồ màu của kênh Hue (với S=1, V=1).
    """
    # Quy đổi góc Hue về [0, 360) và tính các đại lượng trung gian C (Chroma), X, m
    hh = np.mod(h, 360.0)
    c = v * s
    x = c * (1.0 - np.abs(np.mod(hh / 60.0, 2.0) - 1.0))
    m = v - c

    rp = np.zeros_like(hh)
    gp = np.zeros_like(hh)
    bp = np.zeros_like(hh)

    # Phân 6 cung góc 60° trên bánh xe màu để ánh xạ (R', G', B')
    s0 = (hh >= 0.0) & (hh < 60.0)
    s1 = (hh >= 60.0) & (hh < 120.0)
    s2 = (hh >= 120.0) & (hh < 180.0)
    s3 = (hh >= 180.0) & (hh < 240.0)
    s4 = (hh >= 240.0) & (hh < 300.0)
    s5 = hh >= 300.0

    rp[s0], gp[s0], bp[s0] = c[s0], x[s0], 0.0
    rp[s1], gp[s1], bp[s1] = x[s1], c[s1], 0.0
    rp[s2], gp[s2], bp[s2] = 0.0, c[s2], x[s2]
    rp[s3], gp[s3], bp[s3] = 0.0, x[s3], c[s3]
    rp[s4], gp[s4], bp[s4] = x[s4], 0.0, c[s4]
    rp[s5], gp[s5], bp[s5] = c[s5], 0.0, x[s5]

    # Cộng phần bù độ sáng m, nhân 255, kẹp biên [0, 255] và làm tròn sang uint8
    r = np.rint(np.clip((rp + m) * 255.0, 0.0, 255.0)).astype(np.uint8)
    g = np.rint(np.clip((gp + m) * 255.0, 0.0, 255.0)).astype(np.uint8)
    b = np.rint(np.clip((bp + m) * 255.0, 0.0, 255.0)).astype(np.uint8)
    return r, g, b


# --- Các hàm chuyển đổi đơn điểm (dùng cho unit test & thế số trực tiếp vào công thức) ---

def rgb_to_luma_scalar(r: int, g: int, b: int) -> int:
    return int(round(0.299 * r + 0.587 * g + 0.114 * b))


def rgb_to_cmy_scalar(r: int, g: int, b: int) -> Dict[str, float]:
    return {"c": 1.0 - r / 255.0, "m": 1.0 - g / 255.0, "y": 1.0 - b / 255.0}


def rgb_to_cmyk_scalar(r: int, g: int, b: int) -> Dict[str, float]:
    rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
    k = 1.0 - max(rn, gn, bn)
    if k >= 1.0 - 1e-12:
        return {"c": 0.0, "m": 0.0, "y": 0.0, "k": 1.0, "tac": 100.0}
    denom = 1.0 - k
    c = (1.0 - rn - k) / denom
    m = (1.0 - gn - k) / denom
    y = (1.0 - bn - k) / denom
    return {"c": c, "m": m, "y": y, "k": k, "tac": (c + m + y + k) * 100.0}


def rgb_to_hsv_scalar(r: int, g: int, b: int) -> Dict[str, float]:
    rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
    c_max = max(rn, gn, bn)
    c_min = min(rn, gn, bn)
    delta = c_max - c_min

    if delta == 0.0:
        h = 0.0
    elif c_max == rn:
        h = 60.0 * (((gn - bn) / delta) % 6.0)
    elif c_max == gn:
        h = 60.0 * (((bn - rn) / delta) + 2.0)
    else:
        h = 60.0 * (((rn - gn) / delta) + 4.0)

    h = h % 360.0
    s = 0.0 if c_max == 0.0 else delta / c_max
    v = c_max
    return {"h": h, "s": s, "v": v}


def hsv_to_rgb_scalar(h: float, s: float, v: float) -> Dict[str, int]:
    hh = h % 360.0
    c = v * s
    x = c * (1.0 - abs((hh / 60.0) % 2.0 - 1.0))
    m = v - c
    if hh < 60:
        rp, gp, bp = c, x, 0.0
    elif hh < 120:
        rp, gp, bp = x, c, 0.0
    elif hh < 180:
        rp, gp, bp = 0.0, c, x
    elif hh < 240:
        rp, gp, bp = 0.0, x, c
    elif hh < 300:
        rp, gp, bp = x, 0.0, c
    else:
        rp, gp, bp = c, 0.0, x
    return {
        "r": int(round((rp + m) * 255)),
        "g": int(round((gp + m) * 255)),
        "b": int(round((bp + m) * 255)),
    }


def inspect_pixel_detailed(r: int, g: int, b: int, a: int = 255) -> Dict:
    """
    Chuyển đổi 1 pixel qua cả 4 mô hình màu VÀ trả về các giá trị trung gian
    từng bước để thế số trực tiếp trên Thẻ Công Thức.
    """
    rn, gn, bn = r / 255.0, g / 255.0, b / 255.0
    luma = rgb_to_luma_scalar(r, g, b)
    cmy = rgb_to_cmy_scalar(r, g, b)
    cmyk = rgb_to_cmyk_scalar(r, g, b)
    hsv = rgb_to_hsv_scalar(r, g, b)

    c_max = max(rn, gn, bn)
    c_min = min(rn, gn, bn)
    delta = c_max - c_min

    if delta == 0.0:
        hue_branch = "delta == 0"
        hue_formula = "0° (vì Δ = 0)"
    elif c_max == rn:
        raw_mod = ((gn - bn) / delta) % 6.0
        hue_branch = "Cmax == R'"
        hue_formula = f"60° × ((({gn:.3f} − {bn:.3f}) / {delta:.3f}) mod 6) = 60° × {raw_mod:.3f} = {hsv['h']:.1f}°"
    elif c_max == gn:
        hue_branch = "Cmax == G'"
        hue_formula = f"60° × (({bn:.3f} − {rn:.3f}) / {delta:.3f} + 2) = {hsv['h']:.1f}°"
    else:
        hue_branch = "Cmax == B'"
        hue_formula = f"60° × (({rn:.3f} − {gn:.3f}) / {delta:.3f} + 4) = {hsv['h']:.1f}°"

    return {
        "alpha": int(a),
        "hex": f"#{r:02X}{g:02X}{b:02X}",
        "normalized": {
            "r": round(rn, 4),
            "g": round(gn, 4),
            "b": round(bn, 4),
        },
        "rgb": {
            "r": int(r),
            "g": int(g),
            "b": int(b),
            "luma": luma,
        },
        "cmy": {
            "c": round(cmy["c"] * 100.0, 1),
            "m": round(cmy["m"] * 100.0, 1),
            "y": round(cmy["y"] * 100.0, 1),
            "raw": {k: round(v, 4) for k, v in cmy.items()},
        },
        "cmyk": {
            "c": round(cmyk["c"] * 100.0, 1),
            "m": round(cmyk["m"] * 100.0, 1),
            "y": round(cmyk["y"] * 100.0, 1),
            "k": round(cmyk["k"] * 100.0, 1),
            "tac": round(cmyk["tac"], 1),
            "is_black_edge": cmyk["k"] >= 1.0 - 1e-12,
            "denom": round(1.0 - cmyk["k"], 4),
            "raw": {k: round(v, 4) for k, v in cmyk.items() if k != "tac"},
        },
        "hsv": {
            "h": round(hsv["h"], 1),
            "s": round(hsv["s"] * 100.0, 1),
            "v": round(hsv["v"] * 100.0, 1),
            "c_max": round(c_max, 4),
            "c_min": round(c_min, 4),
            "delta": round(delta, 4),
            "hue_branch": hue_branch,
            "hue_formula": hue_formula,
        },
    }


def _pack_rgba(r: np.ndarray, g: np.ndarray, b: np.ndarray, a: np.ndarray) -> np.ndarray:
    """Gộp 4 mảng đơn kênh R, G, B, A thành mảng ảnh RGBA (H, W, 4), đưa pixel trong suốt về 0."""
    out = np.zeros((r.shape[0], r.shape[1], 4), dtype=np.uint8)
    valid = a > 0
    out[:, :, 0] = np.where(valid, r, 0)
    out[:, :, 1] = np.where(valid, g, 0)
    out[:, :, 2] = np.where(valid, b, 0)
    out[:, :, 3] = a
    return out


def build_channel_images(
    rgba: np.ndarray, model: str, view_mode: str = "tint"
) -> List[Dict]:
    """
    Tạo danh sách mảng RGBA cho từng kênh tách riêng của mô hình màu đã chọn.
    Giữ nguyên độ trong suốt (alpha == 0).
    """
    r = rgba[:, :, 0]
    g = rgba[:, :, 1]
    b = rgba[:, :, 2]
    a = rgba[:, :, 3]
    is_gray = view_mode == "grayscale"
    zeros = np.zeros_like(r)
    full = np.full_like(r, 255)

    if model == "rgb":
        luma = rgb_to_luma_array(r, g, b)
        if is_gray:
            img_r = _pack_rgba(r, r, r, a)
            img_g = _pack_rgba(g, g, g, a)
            img_b = _pack_rgba(b, b, b, a)
        else:
            img_r = _pack_rgba(r, zeros, zeros, a)
            img_g = _pack_rgba(zeros, g, zeros, a)
            img_b = _pack_rgba(zeros, zeros, b, a)
        img_y = _pack_rgba(luma, luma, luma, a)
        return [
            {"key": "r", "label": "Kênh Red (R)", "badge": "0–255", "rgba": img_r},
            {"key": "g", "label": "Kênh Green (G)", "badge": "0–255", "rgba": img_g},
            {"key": "b", "label": "Kênh Blue (B)", "badge": "0–255", "rgba": img_b},
            {"key": "luma", "label": "Độ sáng Luma (Y)", "badge": "BT.601", "rgba": img_y},
        ]

    if model == "cmy":
        c255 = 255 - r
        m255 = 255 - g
        y255 = 255 - b
        if is_gray:
            img_c = _pack_rgba(c255, c255, c255, a)
            img_m = _pack_rgba(m255, m255, m255, a)
            img_y = _pack_rgba(y255, y255, y255, a)
        else:
            img_c = _pack_rgba(r, full, full, a)
            img_m = _pack_rgba(full, g, full, a)
            img_y = _pack_rgba(full, full, b, a)
        return [
            {"key": "c", "label": "Kênh Cyan (C)", "badge": "0–100%", "rgba": img_c},
            {"key": "m", "label": "Kênh Magenta (M)", "badge": "0–100%", "rgba": img_m},
            {"key": "y", "label": "Kênh Yellow (Y)", "badge": "0–100%", "rgba": img_y},
        ]

    if model == "cmyk":
        c, m, y, k, tac = rgb_to_cmyk_array(r, g, b)
        c255 = np.rint(c * 255.0).astype(np.uint8)
        m255 = np.rint(m * 255.0).astype(np.uint8)
        y255 = np.rint(y * 255.0).astype(np.uint8)
        k255 = np.rint(k * 255.0).astype(np.uint8)

        if is_gray:
            img_c = _pack_rgba(c255, c255, c255, a)
            img_m = _pack_rgba(m255, m255, m255, a)
            img_y = _pack_rgba(y255, y255, y255, a)
            img_k = _pack_rgba(k255, k255, k255, a)
        else:
            img_c = _pack_rgba(255 - c255, full, full, a)
            img_m = _pack_rgba(full, 255 - m255, full, a)
            img_y = _pack_rgba(full, full, 255 - y255, a)
            inv_k = 255 - k255
            img_k = _pack_rgba(inv_k, inv_k, inv_k, a)

        # Bản đồ nhiệt cảnh báo TAC > 300%
        luma = rgb_to_luma_array(r, g, b).astype(np.float64)
        soft = np.rint(luma * 0.45 + 140.0).astype(np.uint8)
        hr = soft.copy()
        hg = soft.copy()
        hb = soft.copy()

        warn_mid = (tac > 240.0) & (tac <= 300.0)
        warn_high = tac > 300.0
        hr[warn_mid], hg[warn_mid], hb[warn_mid] = 255, 185, 40
        sev = np.clip((tac[warn_high] - 300.0) / 100.0, 0.0, 1.0)
        hr[warn_high] = 255
        hg[warn_high] = np.rint(60.0 * (1.0 - sev)).astype(np.uint8)
        hb[warn_high] = 48
        img_tac = _pack_rgba(hr, hg, hb, a)

        return [
            {"key": "c", "label": "Bản kẽm Cyan (C)", "badge": "0–100%", "rgba": img_c},
            {"key": "m", "label": "Bản kẽm Magenta (M)", "badge": "0–100%", "rgba": img_m},
            {"key": "y", "label": "Bản kẽm Yellow (Y)", "badge": "0–100%", "rgba": img_y},
            {"key": "k", "label": "Bản kẽm Black (K)", "badge": "0–100%", "rgba": img_k},
            {"key": "tac", "label": "Heatmap cảnh báo TAC (>300%)", "badge": "In ấn", "rgba": img_tac},
        ]

    # Hệ màu HSV
    h, s, v = rgb_to_hsv_array(r, g, b)
    s255 = np.floor(np.clip(s, 0.0, 1.0) * 255.0).astype(np.uint8)
    v255 = np.floor(np.clip(v, 0.0, 1.0) * 255.0).astype(np.uint8)

    if is_gray:
        h_gray = np.rint((h / 360.0) * 255.0).astype(np.uint8)
        img_h = _pack_rgba(h_gray, h_gray, h_gray, a)
    else:
        ones = np.ones_like(h)
        hr, hg, hb = hsv_to_rgb_array(h, ones, ones)
        achromatic = s < 0.02
        hr = np.where(achromatic, 225, hr).astype(np.uint8)
        hg = np.where(achromatic, 225, hg).astype(np.uint8)
        hb = np.where(achromatic, 228, hb).astype(np.uint8)
        img_h = _pack_rgba(hr, hg, hb, a)

    img_s = _pack_rgba(s255, s255, s255, a)
    img_v = _pack_rgba(v255, v255, v255, a)

    return [
        {"key": "h", "label": "Sắc độ Hue (H)", "badge": "0°–359°", "rgba": img_h},
        {"key": "s", "label": "Độ bão hòa Saturation (S)", "badge": "0–100%", "rgba": img_s},
        {"key": "v", "label": "Độ sáng Value (V)", "badge": "0–100%", "rgba": img_v},
    ]

