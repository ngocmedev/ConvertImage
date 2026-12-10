"""
evaluation.py
Đánh giá định lượng kết quả phân đoạn & tạo bản đồ sai khác (Diff Map):
- Tỉ lệ Foreground (%)
- Cross-IoU (so khớp giữa RGB và HSV)
- Các chỉ số so với Ground Truth: IoU, Dice (F1), Precision, Recall
- Tỉ lệ nhiễu rời rạc (pixel có ít hơn 2 láng giềng foreground trong lân cận 8 hướng)
- Bản đồ Diff Map (Trắng = Cả hai chọn, Xanh dương = Chỉ RGB, Đỏ = Chỉ HSV)
"""

from typing import Dict, Optional

import numpy as np

from .converters import rgb_to_luma_array


def compute_foreground_ratio(fg_count: int, valid_count: int) -> float:
    """Tính tỉ lệ phần trăm diện tích vùng đối tượng (foreground) trên tổng số pixel hợp lệ."""
    if not valid_count or valid_count <= 0:
        return 0.0
    return round((fg_count / valid_count) * 100.0, 2)


def compute_cross_iou(
    mask_rgb: np.ndarray, mask_hsv: np.ndarray, rgba: Optional[np.ndarray] = None
) -> Dict:
    """Tính chỉ số đồng thuận Cross-IoU = |RGB ∩ HSV| / |RGB ∪ HSV| giữa hai mặt nạ."""
    valid = (rgba[:, :, 3] > 0) if rgba is not None else np.ones_like(mask_rgb, dtype=bool)
    a = (mask_rgb == 255) & valid
    b = (mask_hsv == 255) & valid

    # Giao (cả hai cùng chọn), chỉ RGB chọn, chỉ HSV chọn và Hợp
    intersection = int(np.sum(a & b))
    only_rgb = int(np.sum(a & ~b))
    only_hsv = int(np.sum(~a & b))
    union = intersection + only_rgb + only_hsv
    iou = 1.0 if union == 0 else intersection / union

    return {
        "iou": round(iou, 4),
        "intersection": intersection,
        "union": union,
        "onlyRgb": only_rgb,
        "onlyHsv": only_hsv,
    }


def rgba_to_binary_mask(rgba: np.ndarray) -> np.ndarray:
    """Chuyển ảnh mặt nạ chuẩn (GT) sang mask nhị phân 255/0 dựa theo ngưỡng độ sáng Luma >= 128."""
    valid = rgba[:, :, 3] > 0
    luma = rgb_to_luma_array(rgba[:, :, 0], rgba[:, :, 1], rgba[:, :, 2])
    return np.where(valid & (luma >= 128), 255, 0).astype(np.uint8)


def compute_ground_truth_metrics(
    pred_mask: np.ndarray, gt_mask: np.ndarray, rgba: Optional[np.ndarray] = None
) -> Dict:
    """Đối chiếu mặt nạ dự đoán với mặt nạ chuẩn GT để tính TP, FP, FN, TN và IoU, Dice, Precision, Recall."""
    valid = (rgba[:, :, 3] > 0) if rgba is not None else np.ones_like(pred_mask, dtype=bool)
    pred = (pred_mask == 255) & valid
    truth = (gt_mask >= 128) & valid

    # Bảng nhầm lẫn cấp điểm ảnh: TP (đúng đối tượng), FP (nhận nhầm nền), FN (bỏ sót đối tượng), TN (đúng nền)
    tp = int(np.sum(pred & truth))
    fp = int(np.sum(pred & ~truth))
    fn = int(np.sum(~pred & truth))
    tn = int(np.sum(~pred & ~truth & valid))

    iou_denom = tp + fp + fn
    dice_denom = 2 * tp + fp + fn
    prec_denom = tp + fp
    rec_denom = tp + fn

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "iou": 0.0 if iou_denom == 0 else round(tp / iou_denom, 4),
        "dice": 0.0 if dice_denom == 0 else round((2 * tp) / dice_denom, 4),
        "precision": 0.0 if prec_denom == 0 else round(tp / prec_denom, 4),
        "recall": 0.0 if rec_denom == 0 else round(tp / rec_denom, 4),
    }


def compute_isolated_noise_ratio(mask: np.ndarray) -> Dict:
    """
    Đếm số pixel foreground (255) có ít hơn 2 láng giềng foreground trong lân cận 8 hướng.
    Dùng kỹ thuật cắt mảng có đệm biên (cộng số học thuần từ 8 góc dịch chuyển).
    """
    fg = (mask == 255).astype(np.uint8)
    fg_count = int(np.sum(fg))
    if fg_count == 0:
        return {"isolatedCount": 0, "fgCount": 0, "ratioPercent": 0.0}

    # Đệm viền 1 pixel bằng 0 bao quanh ảnh để dịch 8 hướng không bị lỗi vượt biên
    padded = np.pad(fg, pad_width=1, mode="constant", constant_values=0)
    # Cộng 8 góc dịch chuyển (trên-trái, trên, trên-phải, trái, phải, dưới-trái, dưới, dưới-phải)
    neighbors = (
        padded[:-2, :-2] + padded[:-2, 1:-1] + padded[:-2, 2:]
        + padded[1:-1, :-2]                  + padded[1:-1, 2:]
        + padded[2:, :-2] + padded[2:, 1:-1] + padded[2:, 2:]
    )
    # Điểm foreground có ít hơn 2 láng giềng xung quanh được coi là điểm nhiễu rời rạc
    isolated_count = int(np.sum((fg == 1) & (neighbors < 2)))
    return {
        "isolatedCount": isolated_count,
        "fgCount": fg_count,
        "ratioPercent": round((isolated_count / fg_count) * 100.0, 3),
    }


def build_diff_map(
    mask_rgb: np.ndarray, mask_hsv: np.ndarray, rgba: Optional[np.ndarray] = None
) -> np.ndarray:
    """
    Tạo bản đồ sai khác Diff Map RGBA:
    - Cả RGB & HSV cùng chọn: Trắng (255, 255, 255)
    - Chỉ RGB chọn: Xanh dương (0, 122, 255)
    - Chỉ HSV chọn: Đỏ (255, 59, 48)
    - Không bộ nào chọn: Nền tối trung tính (28, 28, 32)
    """
    h, w = mask_rgb.shape
    out = np.zeros((h, w, 4), dtype=np.uint8)
    valid = (rgba[:, :, 3] > 0) if rgba is not None else np.ones((h, w), dtype=bool)

    r = (mask_rgb == 255) & valid
    hv = (mask_hsv == 255) & valid

    out[valid] = [28, 28, 32, 255]
    out[r & ~hv] = [0, 122, 255, 255]
    out[~r & hv] = [255, 59, 48, 255]
    out[r & hv] = [255, 255, 255, 255]
    return out

