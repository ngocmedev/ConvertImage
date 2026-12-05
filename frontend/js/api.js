/**
 * api.js
 * Client REST API gọn nhẹ giao tiếp với backend Python FastAPI.
 */

async function parseJsonOrThrow(res) {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      if (err.detail) msg = err.detail;
    } catch {
      // Bỏ qua lỗi parse JSON nếu phản hồi không hợp lệ
    }
    throw new Error(msg);
  }
  return res.json();
}

export async function apiConvert({ file, sampleName, model, viewMode }) {
  const form = new FormData();
  if (file) form.append('file', file);
  else if (sampleName) form.append('sample_name', sampleName);
  form.append('model', model);
  form.append('view_mode', viewMode);

  const res = await fetch('/api/convert', { method: 'POST', body: form });
  return parseJsonOrThrow(res);
}

export async function apiInspectPixel({ r, g, b, a = 255, x = null, y = null }) {
  const res = await fetch('/api/inspect-pixel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ r, g, b, a, x, y }),
  });
  return parseJsonOrThrow(res);
}

export async function apiSegment({
  file,
  sampleName,
  gtFile,
  gtSampleName,
  rgbBounds,
  hsvBounds,
  displayMode,
}) {
  const form = new FormData();
  if (file) form.append('file', file);
  else if (sampleName) form.append('sample_name', sampleName);
  if (gtFile) form.append('gt_file', gtFile);
  else if (gtSampleName) form.append('gt_sample_name', gtSampleName);

  form.append('rgb_bounds', JSON.stringify(rgbBounds));
  form.append('hsv_bounds', JSON.stringify(hsvBounds));
  form.append('display_mode', displayMode);

  const res = await fetch('/api/segment', { method: 'POST', body: form });
  return parseJsonOrThrow(res);
}

export async function apiBatchCompare({
  files,
  useSamples,
  rgbBounds,
  hsvBounds,
  displayMode,
}) {
  const form = new FormData();
  if (files && files.length > 0) {
    for (const f of files) form.append('files', f);
  } else {
    form.append('use_samples', useSamples ? 'true' : 'false');
  }
  form.append('rgb_bounds', JSON.stringify(rgbBounds));
  form.append('hsv_bounds', JSON.stringify(hsvBounds));
  form.append('display_mode', displayMode);

  const res = await fetch('/api/batch-compare', { method: 'POST', body: form });
  return parseJsonOrThrow(res);
}

