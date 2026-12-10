/**
 * main.js
 * Bộ điều phối giao diện gọn nhẹ cho Color Studio (mô hình Client-Server Python FastAPI).
 * Mọi phép toán, chuyển đổi màu, đếm histogram, phân đoạn và đánh giá đều chạy trên Python Backend.
 */

import {
  apiBatchCompare,
  apiConvert,
  apiInspectPixel,
  apiSegment,
} from './api.js';
import {
  drawDataUrlToCanvas,
  readCanvasPixelAtEvent,
  renderBase64ChannelGrid,
} from './canvasManager.js';
import { FormulaView } from './formulaView.js';
import { HistogramView } from './histogramView.js';

// --- Trạng thái ứng dụng ---
const state = {
  activeFile: null, // Tệp File hoặc null
  sampleName: '02_shadow_highlights.png',
  gtFile: null,
  gtSampleName: null,
  model: 'rgb',
  viewMode: 'tint',
  histograms: null,
  analysis: null,

  // Tab 2: Phân đoạn màu
  segDisplayMode: 'overlay',
  eyedropperArmed: false,
  rgbBounds: { rMin: 150, rMax: 255, gMin: 0, gMax: 85, bMin: 0, bMax: 95 },
  hsvBounds: { hMin: 342, hMax: 18, sMin: 40, sMax: 100, vMin: 18, vMax: 100 },
  segDebounce: null,

  // Tab 3: Chạy hàng loạt
  batchFiles: null,
  batchDisplayMode: 'binary',
  batchResponse: null,
};

// --- Tham chiếu phần tử DOM ---
const statusText = document.getElementById('statusText');
const uploadProgressWrap = document.getElementById('uploadProgressWrap');
const uploadProgressLabel = document.getElementById('uploadProgressLabel');
const uploadProgressPct = document.getElementById('uploadProgressPct');
const uploadProgressFill = document.getElementById('uploadProgressFill');
const imageInfoGrid = document.getElementById('imageInfoGrid');
const sampleSelect = document.getElementById('sampleSelect');
const imageUploadInput = document.getElementById('imageUploadInput');
const dropZone = document.getElementById('dropZone');
const originalCanvas = document.getElementById('originalCanvas');
const segSourceCanvas = document.getElementById('segSourceCanvas');
const channelGrid = document.getElementById('channelGrid');
const channelsTitle = document.getElementById('channelsTitle');
const channelTimingBadge = document.getElementById('channelTimingBadge');
const imageMetaBadge = document.getElementById('imageMetaBadge');
const validPixelBadge = document.getElementById('validPixelBadge');
const statsTableBody = document.getElementById('statsTableBody');
const insightsList = document.getElementById('insightsList');

// Giao diện ống hút màu (Eyedropper)
const eyedropperCoord = document.getElementById('eyedropperCoord');
const eyeSwatch = document.getElementById('eyeSwatch');
const eyeHex = document.getElementById('eyeHex');
const eyeRgb = document.getElementById('eyeRgb');
const eyeCmy = document.getElementById('eyeCmy');
const eyeCmyk = document.getElementById('eyeCmyk');
const eyeHsv = document.getElementById('eyeHsv');

// Giao diện Tab 2
const segRgbImg = document.getElementById('segRgbImg');
const segHsvImg = document.getElementById('segHsvImg');
const segDiffImg = document.getElementById('segDiffImg');
const segMetricsStrip = document.getElementById('segMetricsStrip');
const rgbTimeBadge = document.getElementById('rgbTimeBadge');
const hsvTimeBadge = document.getElementById('hsvTimeBadge');
const hueWrapBadge = document.getElementById('hueWrapBadge');
const segEyedropperBtn = document.getElementById('segEyedropperBtn');
const segTargetSwatch = document.getElementById('segTargetSwatch');
const segTargetLabel = document.getElementById('segTargetLabel');
const segPickHint = document.getElementById('segPickHint');
const loadSampleGtBtn = document.getElementById('loadSampleGtBtn');
const gtUploadInput = document.getElementById('gtUploadInput');
const clearGtBtn = document.getElementById('clearGtBtn');

// Giao diện Tab 3
const batchTableBody = document.getElementById('batchTableBody');
const batchMatrix = document.getElementById('batchMatrix');
const batchThresholdSummary = document.getElementById('batchThresholdSummary');
const batchProgressBadge = document.getElementById('batchProgressBadge');

const sliders = {
  rMin: document.getElementById('rMin'),
  rMax: document.getElementById('rMax'),
  gMin: document.getElementById('gMin'),
  gMax: document.getElementById('gMax'),
  bMin: document.getElementById('bMin'),
  bMax: document.getElementById('bMax'),
  hMin: document.getElementById('hMin'),
  hMax: document.getElementById('hMax'),
  sMin: document.getElementById('sMin'),
  sMax: document.getElementById('sMax'),
  vMin: document.getElementById('vMin'),
  vMax: document.getElementById('vMax'),
};

const sliderLabels = {
  rMin: document.getElementById('valRMin'),
  rMax: document.getElementById('valRMax'),
  gMin: document.getElementById('valGMin'),
  gMax: document.getElementById('valGMax'),
  bMin: document.getElementById('valBMin'),
  bMax: document.getElementById('valBMax'),
  hMin: document.getElementById('valHMin'),
  hMax: document.getElementById('valHMax'),
  sMin: document.getElementById('valSMin'),
  sMax: document.getElementById('valSMax'),
  vMin: document.getElementById('valVMin'),
  vMax: document.getElementById('valVMax'),
};

const formulaView = new FormulaView();
const histogramView = new HistogramView(
  document.getElementById('histogramCanvas'),
  document.getElementById('histChannelToggles'),
  document.getElementById('histogramTooltip')
);

let progressHideTimer = null;
let progressCreepTimer = null;
let currentProgress = 0;

function setStatus(msg) {
  statusText.textContent = msg;
}

function _clearProgressTimers() {
  if (progressHideTimer) {
    clearTimeout(progressHideTimer);
    progressHideTimer = null;
  }
  if (progressCreepTimer) {
    clearInterval(progressCreepTimer);
    progressCreepTimer = null;
  }
}

// Cập nhật thanh tiến trình tải/xử lý ảnh (0%..100%)
function setProgress(percent, label) {
  _clearProgressTimers();
  const pct = Math.max(0, Math.min(100, Math.round(percent)));
  currentProgress = pct;
  uploadProgressWrap.classList.remove('hidden');
  uploadProgressWrap.setAttribute('aria-valuenow', String(pct));
  uploadProgressLabel.textContent = label;
  uploadProgressPct.textContent = `${pct}%`;
  uploadProgressFill.style.width = `${pct}%`;
}

// Cho thanh tiến trình tự nhích mượt tới maxPct trong lúc chờ Python xử lý ảnh lớn
function startProgressCreep(startPct, maxPct, label) {
  setProgress(startPct, label);
  progressCreepTimer = setInterval(() => {
    if (currentProgress < maxPct) {
      const step = Math.max(1, Math.round((maxPct - currentProgress) * 0.22));
      currentProgress = Math.min(maxPct, currentProgress + step);
      uploadProgressWrap.setAttribute('aria-valuenow', String(currentProgress));
      uploadProgressPct.textContent = `${currentProgress}%`;
      uploadProgressFill.style.width = `${currentProgress}%`;
    }
  }, 160);
}

// Ẩn ngay thanh tiến trình khi gặp lỗi
function hideProgressNow() {
  _clearProgressTimers();
  uploadProgressWrap.classList.add('hidden');
  uploadProgressFill.style.width = '0%';
  currentProgress = 0;
}

// Hoàn tất thanh tiến trình ở 100% rồi tự ẩn sau 900ms
function finishProgress(label = 'Hoàn tất xử lý ảnh!') {
  setProgress(100, label);
  progressHideTimer = setTimeout(() => {
    uploadProgressWrap.classList.add('hidden');
    uploadProgressFill.style.width = '0%';
    currentProgress = 0;
  }, 900);
}

// Kết xuất lưới thông tin kỹ thuật chi tiết của ảnh gốc (kích thước, độ sâu bit, định dạng, dung lượng, Alpha)
function renderImageInfo(meta) {
  if (!meta || !imageInfoGrid) return;
  const transPct = meta.totalPixels > 0
    ? ((meta.transparentPixels / meta.totalPixels) * 100).toFixed(1)
    : '0.0';
  let alphaText = 'Không có (100% đặc)';
  if (meta.transparentPixels > 0) {
    alphaText = `Có · ${meta.transparentPixels.toLocaleString('vi-VN')} px (${transPct}%) trong suốt`;
  } else if (meta.hasAlphaChannel) {
    alphaText = 'Có kênh Alpha (0 px trong suốt)';
  }

  const items = [
    { key: 'Kích thước ảnh', val: `${meta.width} × ${meta.height} px (${meta.aspectRatio} · ${meta.megapixels} MP)` },
    { key: 'Độ sâu bit', val: meta.bitDepthLabel },
    { key: 'Định dạng & Hệ gốc', val: `${meta.format} · Mode ${meta.mode} (${meta.channels} kênh)` },
    { key: 'Dung lượng tệp', val: meta.dpi ? `${meta.fileSizeLabel} · ${meta.dpi}` : meta.fileSizeLabel },
    { key: 'Tổng điểm ảnh', val: `${meta.totalPixels.toLocaleString('vi-VN')} px` },
    { key: 'Độ trong suốt (Alpha)', val: alphaText },
  ];

  imageInfoGrid.innerHTML = items
    .map(
      (it) => `<div class="image-info-item"><span class="image-info-key">${it.key}</span><span class="image-info-val">${it.val}</span></div>`
    )
    .join('');
}

// --- Chuyển đổi giữa các Tab ---
document.querySelectorAll('.main-tabs .seg-btn').forEach((btn) => {
  btn.addEventListener('click', () => {
    const targetId = btn.dataset.tab;
    document.querySelectorAll('.main-tabs .seg-btn').forEach((b) => {
      const active = b === btn;
      b.classList.toggle('active', active);
      b.setAttribute('aria-selected', String(active));
    });
    document.querySelectorAll('.tab-panel').forEach((p) =>
      p.classList.toggle('active', p.id === targetId)
    );
    if (targetId === 'tab-analyze') histogramView.render();
    else if (targetId === 'tab-batch') updateBatchSummary();
  });
});

// --- Điều khiển Tab 1 ---
document.getElementById('colorSpaceControl').addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-btn');
  if (!btn) return;
  state.model = btn.dataset.space;
  document.querySelectorAll('#colorSpaceControl .seg-btn').forEach((b) =>
    b.classList.toggle('active', b === btn)
  );
  formulaView.renderModel(state.model);
  histogramView.setColorSpace(state.model);
  renderStatsTable();
  runConvert();
});

document.getElementById('channelViewModeControl').addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-btn');
  if (!btn) return;
  state.viewMode = btn.dataset.mode;
  document.querySelectorAll('#channelViewModeControl .seg-btn').forEach((b) =>
    b.classList.toggle('active', b === btn)
  );
  runConvert();
});

document.getElementById('histScaleControl').addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-btn');
  if (!btn) return;
  document.querySelectorAll('#histScaleControl .seg-btn').forEach((b) =>
    b.classList.toggle('active', b === btn)
  );
  histogramView.setScaleMode(btn.dataset.scale);
});

// --- Tải ảnh, chọn ảnh mẫu & kéo thả tệp ---
sampleSelect.addEventListener('change', (e) => {
  state.activeFile = null;
  state.sampleName = e.target.value;
  state.gtFile = null;
  state.gtSampleName = null;
  clearGtBtn.classList.add('hidden');
  refreshAllForNewImage();
});

imageUploadInput.addEventListener('change', (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  state.activeFile = file;
  state.sampleName = null;
  state.gtFile = null;
  state.gtSampleName = null;
  clearGtBtn.classList.add('hidden');
  refreshAllForNewImage();
  e.target.value = '';
});

dropZone.addEventListener('dragover', (e) => {
  e.preventDefault();
  dropZone.classList.add('drag-over');
});
dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
dropZone.addEventListener('drop', (e) => {
  e.preventDefault();
  dropZone.classList.remove('drag-over');
  const file = e.dataTransfer?.files?.[0];
  if (file && file.type.startsWith('image/')) {
    state.activeFile = file;
    state.sampleName = null;
    state.gtFile = null;
    state.gtSampleName = null;
    clearGtBtn.classList.add('hidden');
    refreshAllForNewImage();
  }
});

// --- Ống hút màu trên Canvas ảnh gốc Tab 1 (gọi Python /api/inspect-pixel) ---
originalCanvas.addEventListener('click', async (e) => {
  const px = readCanvasPixelAtEvent(originalCanvas, e);
  if (!px) return;
  await inspectPixelAndShow(px, true);
});

async function inspectPixelAndShow(px, showProgress = false) {
  eyedropperCoord.textContent = `x: ${px.x}, y: ${px.y}`;
  if (showProgress) {
    startProgressCreep(30, 80, `Đang soi điểm ảnh (${px.x}, ${px.y}) & thế số...`);
  }
  try {
    const info = await apiInspectPixel(px);
    formulaView.updatePixel(info);

    if (info.alpha === 0) {
      eyeSwatch.style.background = 'transparent';
      eyeHex.textContent = 'Alpha = 0';
      eyeRgb.textContent = 'Trong suốt (bỏ qua)';
      eyeCmy.textContent = '—';
      eyeCmyk.textContent = '—';
      eyeHsv.textContent = '—';
      if (showProgress) finishProgress('Điểm ảnh trong suốt (Alpha = 0).');
      return;
    }

    eyeSwatch.style.background = info.hex;
    eyeHex.textContent = info.hex;
    eyeRgb.textContent = `${info.rgb.r}, ${info.rgb.g}, ${info.rgb.b} (Y:${info.rgb.luma})`;
    eyeCmy.textContent = `${info.cmy.c}%, ${info.cmy.m}%, ${info.cmy.y}%`;
    eyeCmyk.textContent = `${info.cmyk.c}, ${info.cmyk.m}, ${info.cmyk.y}, ${info.cmyk.k}% (TAC ${info.cmyk.tac}%)`;
    eyeHsv.textContent = `${info.hsv.h}°, ${info.hsv.s}%, ${info.hsv.v}%`;
    if (showProgress) finishProgress(`Đã cập nhật thế số tại (${px.x}, ${px.y})!`);
  } catch (err) {
    if (showProgress) hideProgressNow();
    setStatus(`Lỗi soi pixel: ${err.message}`);
  }
}

// --- Điều khiển Tab 2 (gọi Python /api/segment có debounce) ---
const SEG_MODE_LABELS = {
  binary: 'Binary Mask',
  object: 'Áp Mask',
  overlay: 'Overlay',
};

document.getElementById('segDisplayModeControl').addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-btn');
  if (!btn) return;
  state.segDisplayMode = btn.dataset.mode;
  document.querySelectorAll('#segDisplayModeControl .seg-btn').forEach((b) =>
    b.classList.toggle('active', b === btn)
  );
  const modeName = SEG_MODE_LABELS[state.segDisplayMode] || state.segDisplayMode;
  runSegment(false, `Đang chuyển chế độ xem ${modeName}...`, `Đã chuyển sang ${modeName}!`);
});

segEyedropperBtn.addEventListener('click', () => {
  state.eyedropperArmed = !state.eyedropperArmed;
  segEyedropperBtn.classList.toggle('is-active', state.eyedropperArmed);
  segPickHint.textContent = state.eyedropperArmed ? 'Click vào đối tượng trên ảnh' : 'Sẵn sàng';
  segPickHint.classList.toggle('accent', state.eyedropperArmed);
});

segSourceCanvas.addEventListener('click', async (e) => {
  const px = readCanvasPixelAtEvent(segSourceCanvas, e);
  if (!px || px.a === 0) return;
  try {
    startProgressCreep(15, 45, `Đang phân tích màu tại (${px.x}, ${px.y}) & gợi ý ngưỡng...`);
    const info = await apiInspectPixel(px);
    state.rgbBounds = info.suggestedThresholds.rgb;
    state.hsvBounds = info.suggestedThresholds.hsv;
    syncSlidersFromState();
    segTargetSwatch.style.background = info.hex;
    segTargetLabel.textContent = `RGB(${px.r}, ${px.g}, ${px.b})`;
    state.eyedropperArmed = false;
    segEyedropperBtn.classList.remove('is-active');
    segPickHint.textContent = `Đã chọn tại (${px.x}, ${px.y})`;
    segPickHint.classList.remove('accent');
    startProgressCreep(50, 88, 'Đang chạy phân đoạn RGB vs HSV theo màu vừa chọn...');
    await runSegment(true);
    finishProgress(`Đã chọn màu tại (${px.x}, ${px.y}) & phân đoạn xong!`);
  } catch (err) {
    hideProgressNow();
    setStatus(`Lỗi gợi ý ngưỡng: ${err.message}`);
  }
});

loadSampleGtBtn.addEventListener('click', () => {
  state.gtFile = null;
  state.gtSampleName = '02_shadow_highlights_gt.png';
  clearGtBtn.classList.remove('hidden');
  runSegment(false, 'Đang nạp Ground Truth mẫu & tính IoU/Dice...', 'Đã đối chiếu Ground Truth mẫu!');
});

gtUploadInput.addEventListener('change', (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  state.gtFile = file;
  state.gtSampleName = null;
  clearGtBtn.classList.remove('hidden');
  runSegment(false, `Đang tải Mask chuẩn (${file.name}) & chấm điểm...`, 'Đã đối chiếu Mask chuẩn (GT)!');
  e.target.value = '';
});

clearGtBtn.addEventListener('click', () => {
  state.gtFile = null;
  state.gtSampleName = null;
  clearGtBtn.classList.add('hidden');
  runSegment(false, 'Đang xóa Ground Truth & cập nhật phân đoạn...', 'Đã gỡ Ground Truth!');
});

// Gắn cặp thanh trượt Min/Max tuyến tính (R, G, B, S, V): tự động đẩy đầu kia để đảm bảo luôn có min <= max
function bindLinearPair(minKey, maxKey, targetObj) {
  sliders[minKey].addEventListener('input', (e) => {
    const val = Number(e.target.value);
    targetObj[minKey] = val;
    if (val > targetObj[maxKey]) {
      targetObj[maxKey] = val;
      sliders[maxKey].value = String(val);
    }
    updateSliderLabels();
    scheduleSegment();
  });
  sliders[maxKey].addEventListener('input', (e) => {
    const val = Number(e.target.value);
    targetObj[maxKey] = val;
    if (val < targetObj[minKey]) {
      targetObj[minKey] = val;
      sliders[minKey].value = String(val);
    }
    updateSliderLabels();
    scheduleSegment();
  });
}

bindLinearPair('rMin', 'rMax', state.rgbBounds);
bindLinearPair('gMin', 'gMax', state.rgbBounds);
bindLinearPair('bMin', 'bMax', state.rgbBounds);
bindLinearPair('sMin', 'sMax', state.hsvBounds);
bindLinearPair('vMin', 'vMax', state.hsvBounds);

// Thanh trượt Hue vòng tròn: hMin CÓ THỂ > hMax khi quay vòng qua vùng màu Đỏ
sliders.hMin.addEventListener('input', (e) => {
  state.hsvBounds.hMin = Number(e.target.value);
  updateSliderLabels();
  scheduleSegment();
});
sliders.hMax.addEventListener('input', (e) => {
  state.hsvBounds.hMax = Number(e.target.value);
  updateSliderLabels();
  scheduleSegment();
});

function syncSlidersFromState() {
  for (const [k, v] of Object.entries(state.rgbBounds)) sliders[k].value = String(v);
  for (const [k, v] of Object.entries(state.hsvBounds)) sliders[k].value = String(v);
  updateSliderLabels();
}

function updateSliderLabels() {
  sliderLabels.rMin.textContent = `${state.rgbBounds.rMin}`;
  sliderLabels.rMax.textContent = `${state.rgbBounds.rMax}`;
  sliderLabels.gMin.textContent = `${state.rgbBounds.gMin}`;
  sliderLabels.gMax.textContent = `${state.rgbBounds.gMax}`;
  sliderLabels.bMin.textContent = `${state.rgbBounds.bMin}`;
  sliderLabels.bMax.textContent = `${state.rgbBounds.bMax}`;

  sliderLabels.hMin.textContent = `${state.hsvBounds.hMin}°`;
  sliderLabels.hMax.textContent = `${state.hsvBounds.hMax}°`;
  sliderLabels.sMin.textContent = `${state.hsvBounds.sMin}%`;
  sliderLabels.sMax.textContent = `${state.hsvBounds.sMax}%`;
  sliderLabels.vMin.textContent = `${state.hsvBounds.vMin}%`;
  sliderLabels.vMax.textContent = `${state.hsvBounds.vMax}%`;

  const isWrap = state.hsvBounds.hMin > state.hsvBounds.hMax;
  hueWrapBadge.textContent = isWrap ? 'Wrap 0°/360° (Đỏ)' : 'Dải thẳng';
  hueWrapBadge.classList.toggle('accent', isWrap);
  formulaView.renderSegmentationFormulas(state.rgbBounds, state.hsvBounds);
  updateBatchSummary();
}

// Debounce 110ms khi kéo thanh trượt để gom nhiều sự kiện liên tiếp thành 1 lần gọi /api/segment
function scheduleSegment() {
  clearTimeout(state.segDebounce);
  state.segDebounce = setTimeout(() => runSegment(), 110);
}

// --- Điều khiển Tab 3 chạy hàng loạt ---
document.getElementById('loadSampleBatchBtn').addEventListener('click', () => {
  state.batchFiles = null;
  runBatchCompare(true);
});

document.getElementById('batchUploadInput').addEventListener('change', (e) => {
  const files = Array.from(e.target.files || []);
  if (files.length === 0) return;
  state.batchFiles = files;
  runBatchCompare(false);
  e.target.value = '';
});

document.getElementById('runBatchBtn').addEventListener('click', () => {
  runBatchCompare(!state.batchFiles);
});

document.getElementById('batchDisplayModeControl').addEventListener('click', (e) => {
  const btn = e.target.closest('.seg-btn');
  if (!btn) return;
  state.batchDisplayMode = btn.dataset.mode;
  document.querySelectorAll('#batchDisplayModeControl .seg-btn').forEach((b) =>
    b.classList.toggle('active', b === btn)
  );
  if (state.batchResponse) runBatchCompare(!state.batchFiles);
});

document.getElementById('exportCsvBtn').addEventListener('click', () => {
  if (!state.batchResponse) {
    setStatus('Chưa có dữ liệu so sánh để xuất CSV.');
    return;
  }
  downloadFile(state.batchResponse.csvText, 'color-segmentation-benchmark.csv', 'text/csv;charset=utf-8;');
  setStatus('Đã xuất báo cáo CSV từ dữ liệu Python.');
});

document.getElementById('exportJsonBtn').addEventListener('click', () => {
  if (!state.batchResponse) {
    setStatus('Chưa có dữ liệu so sánh để xuất JSON.');
    return;
  }
  const clean = {
    generatedAt: new Date().toISOString(),
    thresholds: { rgb: state.rgbBounds, hsv: state.hsvBounds },
    results: state.batchResponse.results.map(({ name, label, width, height, metrics }) => ({
      name, label, width, height, metrics,
    })),
  };
  downloadFile(JSON.stringify(clean, null, 2), 'color-segmentation-benchmark.json', 'application/json;charset=utf-8;');
  setStatus('Đã xuất báo cáo JSON.');
});

// Tạo Blob ngay trên trình duyệt để tải tệp báo cáo CSV / JSON về máy người dùng
function downloadFile(content, filename, mime) {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

function updateBatchSummary() {
  const r = state.rgbBounds;
  const h = state.hsvBounds;
  batchThresholdSummary.innerHTML =
    `<strong>RGB:</strong> R[${r.rMin}..${r.rMax}], G[${r.gMin}..${r.gMax}], B[${r.bMin}..${r.bMax}] ` +
    `&nbsp;·&nbsp; ` +
    `<strong>HSV:</strong> H[${h.hMin}°..${h.hMax}°${h.hMin > h.hMax ? ' wrap' : ''}], S[${h.sMin}..${h.sMax}%], V[${h.vMin}..${h.vMax}%]`;
}

// --- Điều phối gọi API ---
// Khi nạp ảnh mới: chạy nối tiếp chuyển đổi (Tab 1) -> phân đoạn (Tab 2) -> tự soi pixel giữa ảnh
async function refreshAllForNewImage() {
  const srcName = state.activeFile ? state.activeFile.name : state.sampleName;
  setProgress(15, `Đang tải & giải mã ${srcName}...`);
  await runConvert(true);
  startProgressCreep(68, 86, 'Đang chạy phân đoạn RGB vs HSV...');
  await runSegment(true);
  setProgress(90, 'Đang soi điểm ảnh trung tâm & thế số...');
  // Tự động kiểm tra điểm ảnh quả táo đỏ ở giữa để điền sẵn phần Thay số trực tiếp
  const cx = Math.floor(originalCanvas.width / 2);
  const cy = Math.floor(originalCanvas.height * 0.54);
  if (cx > 0 && cy > 0) {
    const ctx = originalCanvas.getContext('2d', { willReadFrequently: true });
    const d = ctx.getImageData(cx, cy, 1, 1).data;
    await inspectPixelAndShow({ x: cx, y: cy, r: d[0], g: d[1], b: d[2], a: d[3] });
  }
  finishProgress('Hoàn tất nạp & phân tích ảnh!');
}

// Gọi /api/convert và cập nhật ảnh gốc, lưới kênh màu, Histogram, bảng thống kê và 5 nhận xét
async function runConvert(fromImageLoad = false) {
  try {
    if (!fromImageLoad) {
      startProgressCreep(22, 85, `Đang chuyển đổi mô hình ${state.model.toUpperCase()}...`);
    } else {
      startProgressCreep(25, 58, `Đang tách kênh ${state.model.toUpperCase()} & tính Histogram...`);
    }
    setStatus(`Đang xử lý chuyển đổi ${state.model.toUpperCase()} trên Python Backend...`);
    const data = await apiConvert({
      file: state.activeFile,
      sampleName: state.sampleName,
      model: state.model,
      viewMode: state.viewMode,
    });

    if (fromImageLoad) {
      setProgress(60, 'Đang vẽ ảnh gốc, kênh màu & biểu đồ Histogram...');
    }

    state.histograms = data.histograms;
    state.analysis = data.analysis;

    await drawDataUrlToCanvas(originalCanvas, data.originalImage);
    await drawDataUrlToCanvas(segSourceCanvas, data.originalImage);
    renderBase64ChannelGrid(channelGrid, data.channels);
    renderImageInfo(data.imageMeta);

    const titles = {
      rgb: 'Tách kênh mô hình RGB + Luma (BT.601)',
      cmy: 'Tách kênh mô hình CMY (Hệ màu trừ)',
      cmyk: 'Tách 4 bản kẽm CMYK + Heatmap cảnh báo TAC > 300%',
      hsv: 'Tách kênh mô hình HSV (Hue · Saturation · Value)',
    };
    channelsTitle.textContent = titles[state.model];
    channelTimingBadge.textContent = `${data.elapsedMs} ms (Python)`;
    const bitShort = data.imageMeta ? ` · ${data.imageMeta.totalBitDepth}-bit ${data.imageMeta.format}` : '';
    imageMetaBadge.textContent = `${data.name} · ${data.width}×${data.height} px${bitShort}`;

    const transText =
      data.histograms.transparentPixels > 0
        ? ` (bỏ qua ${data.histograms.transparentPixels.toLocaleString('vi-VN')} px trong suốt)`
        : '';
    validPixelBadge.textContent = `${data.histograms.validPixels.toLocaleString('vi-VN')} px${transText}`;

    histogramView.setData(state.histograms, state.model);
    renderStatsTable();
    renderInsights();
    setStatus(`Sẵn sàng: Python xử lý ${data.name} (${state.model.toUpperCase()}) trong ${data.elapsedMs} ms.`);
    if (!fromImageLoad) {
      finishProgress(`Đã chuyển đổi ${state.model.toUpperCase()} xong!`);
    }
  } catch (err) {
    hideProgressNow();
    setStatus(`Lỗi /api/convert: ${err.message}`);
  }
}

// Gọi /api/segment và cập nhật 3 ảnh kết quả (RGB, HSV, Diff Map) cùng các ô chỉ số so sánh
async function runSegment(
  fromParent = false,
  progressLabel = 'Đang chạy phân đoạn RGB vs HSV trên Python...',
  doneLabel = 'Hoàn tất phân đoạn RGB vs HSV!'
) {
  try {
    if (!fromParent) {
      startProgressCreep(20, 85, progressLabel);
      setStatus(progressLabel);
    }
    const data = await apiSegment({
      file: state.activeFile,
      sampleName: state.sampleName,
      gtFile: state.gtFile,
      gtSampleName: state.gtSampleName,
      rgbBounds: state.rgbBounds,
      hsvBounds: state.hsvBounds,
      displayMode: state.segDisplayMode,
    });

    segRgbImg.src = data.rgbImage;
    segHsvImg.src = data.hsvImage;
    segDiffImg.src = data.diffImage;

    const m = data.metrics;
    rgbTimeBadge.textContent = `${m.rgb.elapsedMs.toFixed(2)} ms`;
    hsvTimeBadge.textContent = `${m.hsv.elapsedMs.toFixed(2)} ms`;

    const tiles = [
      { label: 'Diện tích FG (RGB)', value: `${m.rgb.fgPercent.toFixed(2)}%` },
      { label: 'Diện tích FG (HSV)', value: `${m.hsv.fgPercent.toFixed(2)}%`, accent: true },
      { label: 'Cross-IoU (RGB ∩ HSV)', value: m.crossIoU.toFixed(4) },
      { label: 'Nhiễu rời rạc RGB', value: `${m.rgb.noiseRatio.toFixed(2)}%` },
      { label: 'Nhiễu rời rạc HSV', value: `${m.hsv.noiseRatio.toFixed(2)}%` },
    ];
    if (m.rgb.gt && m.hsv.gt) {
      tiles.push(
        { label: 'GT IoU (RGB / HSV)', value: `${m.rgb.gt.iou.toFixed(3)} / ${m.hsv.gt.iou.toFixed(3)}`, accent: true },
        { label: 'GT Dice (RGB / HSV)', value: `${m.rgb.gt.dice.toFixed(3)} / ${m.hsv.gt.dice.toFixed(3)}` },
        { label: 'GT Recall (RGB / HSV)', value: `${(m.rgb.gt.recall * 100).toFixed(1)}% / ${(m.hsv.gt.recall * 100).toFixed(1)}%` }
      );
    }

    segMetricsStrip.innerHTML = tiles
      .map(
        (t) => `<div class="metric-tile"><span>${t.label}</span><strong class="${t.accent ? 'accent' : ''}">${t.value}</strong></div>`
      )
      .join('');

    if (!fromParent) {
      setStatus(`Sẵn sàng: ${doneLabel} (RGB ${m.rgb.elapsedMs.toFixed(1)} ms · HSV ${m.hsv.elapsedMs.toFixed(1)} ms).`);
      finishProgress(doneLabel);
    }
  } catch (err) {
    if (!fromParent) hideProgressNow();
    setStatus(`Lỗi /api/segment: ${err.message}`);
  }
}

// Gọi /api/batch-compare và dựng bảng số liệu + ma trận 4 cột cho toàn bộ tập ảnh
async function runBatchCompare(useSamples) {
  try {
    batchProgressBadge.textContent = 'Đang chạy trên Python...';
    batchProgressBadge.classList.add('accent');
    setStatus('Đang gửi tập ảnh lên Python /api/batch-compare...');
    startProgressCreep(15, 88, useSamples ? 'Đang chạy so sánh 5 ảnh mẫu trên Python...' : 'Đang chạy so sánh tập ảnh tải lên...');

    const data = await apiBatchCompare({
      files: useSamples ? null : state.batchFiles,
      useSamples,
      rgbBounds: state.rgbBounds,
      hsvBounds: state.hsvBounds,
      displayMode: state.batchDisplayMode,
    });

    state.batchResponse = data;
    batchTableBody.innerHTML = '';
    batchMatrix.innerHTML = '';

    for (const item of data.results) {
      const m = item.metrics;
      const gtCell =
        m.gtRgb && m.gtHsv
          ? `RGB: ${m.gtRgb.iou.toFixed(3)} / ${m.gtRgb.dice.toFixed(3)}<br/>HSV: <strong>${m.gtHsv.iou.toFixed(3)} / ${m.gtHsv.dice.toFixed(3)}</strong>`
          : '—';

      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${item.label}</td>
        <td>${m.fgPctRgb.toFixed(2)}%</td>
        <td><strong>${m.fgPctHsv.toFixed(2)}%</strong></td>
        <td>${m.crossIoU.toFixed(4)}</td>
        <td>${m.noiseRgb.toFixed(2)}%</td>
        <td>${m.noiseHsv.toFixed(2)}%</td>
        <td>${m.timeRgbMs.toFixed(2)}</td>
        <td>${m.timeHsvMs.toFixed(2)}</td>
        <td>${gtCell}</td>
      `;
      batchTableBody.appendChild(tr);

      const row = document.createElement('div');
      row.className = 'batch-row';
      row.innerHTML = `
        <div class="batch-row-head">
          <span class="batch-row-title">${item.label} <span class="mono-text">(${item.width}×${item.height})</span></span>
          <span class="pill-badge">FG RGB: ${m.fgPctRgb.toFixed(1)}% · FG HSV: ${m.fgPctHsv.toFixed(1)}% · Cross-IoU: ${m.crossIoU.toFixed(3)}</span>
        </div>
        <div class="batch-row-grid">
          <div class="batch-cell"><div class="batch-cell-label">Ảnh gốc</div><div class="canvas-stage checkerboard"><img src="${item.originalImage}" alt="Ảnh gốc" /></div></div>
          <div class="batch-cell"><div class="batch-cell-label">Mask RGB (${m.fgPctRgb.toFixed(1)}%)</div><div class="canvas-stage checkerboard"><img src="${item.rgbImage}" alt="Mask RGB" /></div></div>
          <div class="batch-cell"><div class="batch-cell-label">Mask HSV (${m.fgPctHsv.toFixed(1)}%)</div><div class="canvas-stage checkerboard"><img src="${item.hsvImage}" alt="Mask HSV" /></div></div>
          <div class="batch-cell"><div class="batch-cell-label">Diff Map (Trắng/Xanh/Đỏ)</div><div class="canvas-stage checkerboard"><img src="${item.diffImage}" alt="Diff Map" /></div></div>
        </div>
      `;
      batchMatrix.appendChild(row);
    }

    batchProgressBadge.textContent = `Hoàn tất ${data.count} ảnh`;
    batchProgressBadge.classList.remove('accent');
    setStatus(`Đã hoàn tất so sánh tập ${data.count} ảnh trên Python Backend.`);
    finishProgress(`Hoàn tất so sánh ${data.count} ảnh!`);
  } catch (err) {
    hideProgressNow();
    batchProgressBadge.textContent = 'Lỗi';
    batchProgressBadge.classList.remove('accent');
    setStatus(`Lỗi /api/batch-compare: ${err.message}`);
  }
}

// --- Kết xuất bảng thống kê & nhận định tự động ở Tab 1 ---
const STATS_ROW_LABELS = {
  rgb: [['r', 'Red (R)', ''], ['g', 'Green (G)', ''], ['b', 'Blue (B)', ''], ['luma', 'Luma (Y)', '']],
  cmy: [['c', 'Cyan (C)', '%'], ['m', 'Magenta (M)', '%'], ['y', 'Yellow (Y)', '%']],
  cmyk: [['c', 'Cyan (C)', '%'], ['m', 'Magenta (M)', '%'], ['y', 'Yellow (Y)', '%'], ['k', 'Black (K)', '%']],
  hsv: [['h', 'Hue (H)', '°'], ['s', 'Saturation (S)', '%'], ['v', 'Value (V)', '%']],
};

function renderStatsTable() {
  if (!state.analysis) return;
  const spaceStats = state.analysis.stats[state.model];
  const rows = STATS_ROW_LABELS[state.model] || [];
  statsTableBody.innerHTML = rows
    .map(([key, label, unit]) => {
      const s = spaceStats[key];
      return `<tr><td>${label}</td><td>${s.min}${unit}</td><td>${s.max}${unit}</td><td>${s.mean.toFixed(1)}${unit}</td><td>${s.median}${unit}</td><td>${s.stdDev.toFixed(1)}</td><td>${s.entropy.toFixed(2)}</td></tr>`;
    })
    .join('');
}

function renderInsights() {
  if (!state.analysis) return;
  const ins = state.analysis.insights;
  const domHtml = ins.dominantHue
    ? `<span class="color-swatch" style="width:14px;height:14px;border-radius:4px;background:${ins.dominantHue.cssColor}"></span>${ins.dominantHue.name} (${ins.dominantHue.angle}° · ${ins.dominantHue.chromaticPercent}% vùng màu)`
    : 'Ảnh trung tính / Ít sắc độ';
  const tacHtml = ins.tac.warning
    ? `<span class="insight-val warn">Cảnh báo: ${ins.tac.over300Percent}% px &gt; 300% (Max ${ins.tac.maxTac}%)</span>`
    : `<span class="insight-val">An toàn in ấn (TB ${ins.tac.meanTac}%, Max ${ins.tac.maxTac}%)</span>`;

  insightsList.innerHTML = `
    <div class="insight-item"><span class="insight-key">Phơi sáng (Kênh V)</span><span class="insight-val ${ins.exposureStatus === 'warn' ? 'warn' : ''}">${ins.exposureLabel} (V̄ = ${ins.vMean}%)</span></div>
    <div class="insight-item"><span class="insight-key">Sắc độ chủ đạo (Kênh H)</span><span class="insight-val">${domHtml}</span></div>
    <div class="insight-item"><span class="insight-key">Độ tương phản &amp; Chi tiết</span><span class="insight-val">${ins.contrastLabel} (σ = ${ins.lumaStd}, E = ${ins.lumaEntropy} bit)</span></div>
    <div class="insight-item"><span class="insight-key">Thiên hướng màu</span><span class="insight-val">${ins.colorCast}</span></div>
    <div class="insight-item"><span class="insight-key">Độ phủ mực in (CMYK TAC)</span>${tacHtml}</div>
  `;
}

// --- Khởi chạy ban đầu ---
formulaView.renderModel(state.model);
syncSlidersFromState();
refreshAllForNewImage();

