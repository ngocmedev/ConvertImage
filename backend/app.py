"""
backend/app.py
Máy chủ Web FastAPI cung cấp các REST API thuần toán học bằng Python cho
chuyển đổi hệ màu, thống kê histogram, phân đoạn RGB/HSV, so sánh hàng loạt,
và phục vụ giao diện frontend iOS Glassmorphism.
"""

import csv
import io
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

# Tự động thêm thư mục gốc dự án vào sys.path để chạy trực tiếp `python backend\app.py` không lỗi import
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.core.analytics import analyze_all_spaces
from backend.core.converters import build_channel_images, inspect_pixel_detailed
from backend.core.evaluation import (
    build_diff_map,
    compute_cross_iou,
    compute_foreground_ratio,
    compute_ground_truth_metrics,
    compute_isolated_noise_ratio,
    rgba_to_binary_mask,
)
from backend.core.histogram import compute_histograms
from backend.core.image_io import (
    decode_image_bytes,
    decode_image_bytes_with_meta,
    decode_image_path,
    decode_image_path_with_meta,
    encode_rgba_to_base64_png,
)
from backend.core.segmentation import (
    render_segmentation_view,
    segment_hsv,
    segment_rgb,
    suggest_thresholds_from_color,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
FRONTEND_DIR = PROJECT_ROOT / "frontend"
SAMPLE_DIR = PROJECT_ROOT / "sample-dataset"

SAMPLE_DATASET = [
    {
        "id": "sample-1",
        "name": "01_uniform_lighting.png",
        "label": "Nhóm 1: Ánh sáng chuẩn",
        "gt": None,
    },
    {
        "id": "sample-2",
        "name": "02_shadow_highlights.png",
        "label": "Nhóm 2: Bóng đổ & Chênh sáng",
        "gt": "02_shadow_highlights_gt.png",
    },
    {
        "id": "sample-3",
        "name": "03_color_cast.png",
        "label": "Nhóm 3: Ám màu ánh sáng",
        "gt": None,
    },
    {
        "id": "sample-4",
        "name": "04_cluttered_background.png",
        "label": "Nhóm 4: Nền phức tạp",
        "gt": None,
    },
    {
        "id": "sample-5",
        "name": "05_transparent_alpha.png",
        "label": "Nhóm 5: PNG trong suốt (A=0)",
        "gt": None,
    },
]

app = FastAPI(
    title="Color Studio Python API",
    description="Manual pure-math RGB/CMY/CMYK/HSV conversion, Histogram, Analytics & Segmentation",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def _resolve_sample_path(sample_name: str) -> Path:
    """Lấy đường dẫn an toàn tới ảnh mẫu trong sample-dataset/ (chặn đường dẫn kiểu ../)."""
    safe_name = Path(sample_name).name
    path = SAMPLE_DIR / safe_name
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Không tìm thấy ảnh mẫu: {safe_name}")
    return path

# Tiếp nhận ảnh & Đọc thông tin kỹ thuật (Metadata)
async def _load_rgba_with_meta_from_request(
    file: Optional[UploadFile], sample_name: Optional[str]
):
    """Đọc ảnh đầu vào kèm metadata kỹ thuật (độ sâu bit, định dạng, dung lượng, tỉ lệ)."""
    if file is not None:
        raw_bytes = await file.read()
        rgba, meta = decode_image_bytes_with_meta(raw_bytes)
        return rgba, (file.filename or "uploaded.png"), meta
    if sample_name:
        path = _resolve_sample_path(sample_name)
        rgba, meta = decode_image_path_with_meta(path)
        return rgba, path.name, meta
    raise HTTPException(status_code=400, detail="Cần cung cấp tệp ảnh hoặc tên ảnh mẫu.")


async def _load_rgba_from_request(
    file: Optional[UploadFile], sample_name: Optional[str]
):
    """Đọc ảnh đầu vào (ưu tiên tệp upload, sau đó tới tên ảnh mẫu) thành mảng RGBA và tên tệp."""
    if file is not None:
        raw_bytes = await file.read()
        return decode_image_bytes(raw_bytes), (file.filename or "uploaded.png")
    if sample_name:
        path = _resolve_sample_path(sample_name)
        return decode_image_path(path), path.name
    raise HTTPException(status_code=400, detail="Cần cung cấp tệp ảnh hoặc tên ảnh mẫu.")


class InspectPixelRequest(BaseModel):
    """Dữ liệu JSON đầu vào cho API soi chi tiết 1 điểm ảnh."""
    r: int
    g: int
    b: int
    a: int = 255
    x: Optional[int] = None
    y: Optional[int] = None

# Chuyển đổi 4 hệ màu & Tách kênh
@app.post("/api/convert")
async def api_convert(
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    model: str = Form("rgb"),
    view_mode: str = Form("tint"),
):
    """API Tab 1: Chuyển đổi hệ màu, tách kênh, tính Histogram và phân tích thống kê tự động."""
    model = model.lower()
    if model not in ("rgb", "cmy", "cmyk", "hsv"):
        raise HTTPException(status_code=400, detail=f"Mô hình màu không hợp lệ: {model}")

    t0 = time.perf_counter()
    rgba, name, image_meta = await _load_rgba_with_meta_from_request(file, sample_name)
    height, width, _ = rgba.shape

    channels_raw = build_channel_images(rgba, model, view_mode)
    channels_out = [
        {
            "key": ch["key"],
            "label": ch["label"],
            "badge": ch["badge"],
            "image": encode_rgba_to_base64_png(ch["rgba"]),
        }
        for ch in channels_raw
    ]

    histograms = compute_histograms(rgba)
    analysis = analyze_all_spaces(histograms)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    image_meta["validPixels"] = histograms["validPixels"]
    image_meta["transparentPixels"] = histograms["transparentPixels"]

    return {
        "name": name,
        "width": width,
        "height": height,
        "model": model,
        "viewMode": view_mode,
        "elapsedMs": elapsed_ms,
        "imageMeta": image_meta,
        "originalImage": encode_rgba_to_base64_png(rgba),
        "channels": channels_out,
        "histograms": histograms,
        "analysis": analysis,
    }
#...

@app.post("/api/inspect-pixel")
async def api_inspect_pixel(req: InspectPixelRequest):
    """API Eyedropper: Soi 1 điểm ảnh qua 4 hệ màu, trả các bước thế số và bộ ngưỡng gợi ý."""
    # Kẹp chặt giá trị màu về miền 8-bit hợp lệ [0, 255]
    r = max(0, min(255, req.r))
    g = max(0, min(255, req.g))
    b = max(0, min(255, req.b))
    a = max(0, min(255, req.a))

    detail = inspect_pixel_detailed(r, g, b, a)
    suggested = suggest_thresholds_from_color(r, g, b)
    return {
        "x": req.x,
        "y": req.y,
        **detail,
        "suggestedThresholds": suggested,
    }


@app.post("/api/segment")
async def api_segment(
    file: Optional[UploadFile] = File(None),
    sample_name: Optional[str] = Form(None),
    gt_file: Optional[UploadFile] = File(None),
    gt_sample_name: Optional[str] = Form(None),
    rgb_bounds: str = Form(...),
    hsv_bounds: str = Form(...),
    display_mode: str = Form("overlay"),
):
    """API Tab 2: Phân đoạn song song RGB & HSV, tính chỉ số đánh giá (kèm GT nếu có) và dựng Diff Map."""
    try:
        rgb_b: Dict[str, int] = json.loads(rgb_bounds)
        hsv_b: Dict[str, float] = json.loads(hsv_bounds)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"JSON ngưỡng không hợp lệ: {exc}")

    rgba, name = await _load_rgba_from_request(file, sample_name)
    height, width, _ = rgba.shape

    gt_mask = None
    if gt_file is not None:
        gt_rgba = decode_image_bytes(await gt_file.read())
        if gt_rgba.shape[:2] != (height, width):
            raise HTTPException(
                status_code=400,
                detail=f"Kích thước Mask GT ({gt_rgba.shape[1]}×{gt_rgba.shape[0]}) không khớp ảnh gốc ({width}×{height}).",
            )
        gt_mask = rgba_to_binary_mask(gt_rgba)
    elif gt_sample_name:
        gt_rgba = decode_image_path(_resolve_sample_path(gt_sample_name))
        if gt_rgba.shape[:2] == (height, width):
            gt_mask = rgba_to_binary_mask(gt_rgba)

    res_rgb = segment_rgb(rgba, rgb_b)
    res_hsv = segment_hsv(rgba, hsv_b)

    fg_pct_rgb = compute_foreground_ratio(res_rgb["fgCount"], res_rgb["validCount"])
    fg_pct_hsv = compute_foreground_ratio(res_hsv["fgCount"], res_hsv["validCount"])
    cross = compute_cross_iou(res_rgb["mask"], res_hsv["mask"], rgba)
    noise_rgb = compute_isolated_noise_ratio(res_rgb["mask"])
    noise_hsv = compute_isolated_noise_ratio(res_hsv["mask"])

    gt_rgb = compute_ground_truth_metrics(res_rgb["mask"], gt_mask, rgba) if gt_mask is not None else None
    gt_hsv = compute_ground_truth_metrics(res_hsv["mask"], gt_mask, rgba) if gt_mask is not None else None

    rgb_view = render_segmentation_view(rgba, res_rgb["mask"], display_mode, (0, 122, 255))
    hsv_view = render_segmentation_view(rgba, res_hsv["mask"], display_mode, (255, 59, 48))
    diff_view = build_diff_map(res_rgb["mask"], res_hsv["mask"], rgba)

    return {
        "name": name,
        "width": width,
        "height": height,
        "displayMode": display_mode,
        "rgbImage": encode_rgba_to_base64_png(rgb_view),
        "hsvImage": encode_rgba_to_base64_png(hsv_view),
        "diffImage": encode_rgba_to_base64_png(diff_view),
        "metrics": {
            "validCount": res_rgb["validCount"],
            "rgb": {
                "fgCount": res_rgb["fgCount"],
                "fgPercent": fg_pct_rgb,
                "noiseRatio": noise_rgb["ratioPercent"],
                "isolatedCount": noise_rgb["isolatedCount"],
                "elapsedMs": res_rgb["elapsedMs"],
                "gt": gt_rgb,
            },
            "hsv": {
                "fgCount": res_hsv["fgCount"],
                "fgPercent": fg_pct_hsv,
                "noiseRatio": noise_hsv["ratioPercent"],
                "isolatedCount": noise_hsv["isolatedCount"],
                "elapsedMs": res_hsv["elapsedMs"],
                "gt": gt_hsv,
            },
            "crossIoU": cross["iou"],
            "onlyRgb": cross["onlyRgb"],
            "onlyHsv": cross["onlyHsv"],
            "bothCount": cross["intersection"],
        },
    }


@app.post("/api/batch-compare")
async def api_batch_compare(
    files: Optional[List[UploadFile]] = File(None),
    use_samples: bool = Form(False),
    rgb_bounds: str = Form(...),
    hsv_bounds: str = Form(...),
    display_mode: str = Form("binary"),
):
    """API Tab 3: Chạy phân đoạn RGB vs HSV hàng loạt trên tập ảnh và xuất sẵn nội dung CSV."""
    try:
        rgb_b: Dict[str, int] = json.loads(rgb_bounds)
        hsv_b: Dict[str, float] = json.loads(hsv_bounds)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"JSON ngưỡng không hợp lệ: {exc}")

    items = []
    if files:
        for idx, f in enumerate(files):
            rgba = decode_image_bytes(await f.read())
            items.append(
                {
                    "id": f"upload-{idx}",
                    "name": f.filename or f"image_{idx}.png",
                    "label": f.filename or f"image_{idx}.png",
                    "rgba": rgba,
                    "gt_mask": None,
                }
            )
    elif use_samples:
        for s in SAMPLE_DATASET:
            rgba = decode_image_path(_resolve_sample_path(s["name"]))
            gt_mask = None
            if s["gt"]:
                gt_rgba = decode_image_path(_resolve_sample_path(s["gt"]))
                if gt_rgba.shape[:2] == rgba.shape[:2]:
                    gt_mask = rgba_to_binary_mask(gt_rgba)
            items.append(
                {
                    "id": s["id"],
                    "name": s["name"],
                    "label": s["label"],
                    "rgba": rgba,
                    "gt_mask": gt_mask,
                }
            )
    else:
        raise HTTPException(status_code=400, detail="Cần chọn tải nhiều ảnh hoặc dùng tập ảnh mẫu.")

    results = []
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(
        [
            "Image",
            "Width",
            "Height",
            "FG_RGB_Percent",
            "FG_HSV_Percent",
            "Cross_IoU",
            "Noise_RGB_Percent",
            "Noise_HSV_Percent",
            "Time_RGB_ms",
            "Time_HSV_ms",
            "GT_IoU_RGB",
            "GT_Dice_RGB",
            "GT_IoU_HSV",
            "GT_Dice_HSV",
        ]
    )

    for item in items:
        rgba = item["rgba"]
        h, w, _ = rgba.shape
        res_rgb = segment_rgb(rgba, rgb_b)
        res_hsv = segment_hsv(rgba, hsv_b)

        fg_rgb = compute_foreground_ratio(res_rgb["fgCount"], res_rgb["validCount"])
        fg_hsv = compute_foreground_ratio(res_hsv["fgCount"], res_hsv["validCount"])
        cross = compute_cross_iou(res_rgb["mask"], res_hsv["mask"], rgba)
        n_rgb = compute_isolated_noise_ratio(res_rgb["mask"])
        n_hsv = compute_isolated_noise_ratio(res_hsv["mask"])

        gt_mask = item["gt_mask"]
        gt_rgb = compute_ground_truth_metrics(res_rgb["mask"], gt_mask, rgba) if gt_mask is not None else None
        gt_hsv = compute_ground_truth_metrics(res_hsv["mask"], gt_mask, rgba) if gt_mask is not None else None

        rgb_view = render_segmentation_view(rgba, res_rgb["mask"], display_mode, (0, 122, 255))
        hsv_view = render_segmentation_view(rgba, res_hsv["mask"], display_mode, (255, 59, 48))
        diff_view = build_diff_map(res_rgb["mask"], res_hsv["mask"], rgba)

        metrics = {
            "validCount": res_rgb["validCount"],
            "fgPctRgb": fg_rgb,
            "fgPctHsv": fg_hsv,
            "crossIoU": cross["iou"],
            "onlyRgb": cross["onlyRgb"],
            "onlyHsv": cross["onlyHsv"],
            "bothCount": cross["intersection"],
            "noiseRgb": n_rgb["ratioPercent"],
            "noiseHsv": n_hsv["ratioPercent"],
            "timeRgbMs": res_rgb["elapsedMs"],
            "timeHsvMs": res_hsv["elapsedMs"],
            "gtRgb": gt_rgb,
            "gtHsv": gt_hsv,
        }

        results.append(
            {
                "id": item["id"],
                "name": item["name"],
                "label": item["label"],
                "width": w,
                "height": h,
                "originalImage": encode_rgba_to_base64_png(rgba),
                "rgbImage": encode_rgba_to_base64_png(rgb_view),
                "hsvImage": encode_rgba_to_base64_png(hsv_view),
                "diffImage": encode_rgba_to_base64_png(diff_view),
                "metrics": metrics,
            }
        )

        writer.writerow(
            [
                item["label"],
                w,
                h,
                fg_rgb,
                fg_hsv,
                cross["iou"],
                n_rgb["ratioPercent"],
                n_hsv["ratioPercent"],
                res_rgb["elapsedMs"],
                res_hsv["elapsedMs"],
                gt_rgb["iou"] if gt_rgb else "",
                gt_rgb["dice"] if gt_rgb else "",
                gt_hsv["iou"] if gt_hsv else "",
                gt_hsv["dice"] if gt_hsv else "",
            ]
        )

    return {
        "count": len(results),
        "results": results,
        "csvText": "\ufeff" + csv_buf.getvalue(),
    }


# Phục vụ tập ảnh mẫu và tài nguyên tĩnh của frontend
if SAMPLE_DIR.is_dir():
    app.mount("/sample-dataset", StaticFiles(directory=str(SAMPLE_DIR)), name="sample-dataset")

if FRONTEND_DIR.is_dir():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")

    @app.get("/")
    async def serve_index():
        return FileResponse(str(FRONTEND_DIR / "index.html"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8008)

