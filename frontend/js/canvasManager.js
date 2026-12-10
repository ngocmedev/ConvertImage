/**
 * canvasManager.js
 * Tiện ích giao diện gọn nhẹ để vẽ ảnh PNG Base64 từ Python Backend lên canvas/thẻ
 * và đọc chính xác tọa độ điểm ảnh (R, G, B, A) cho công cụ ống hút màu (Eyedropper).
 */

// Tải chuỗi ảnh Base64 từ Python rồi vẽ lên Canvas theo đúng kích thước gốc (naturalWidth × naturalHeight)
export async function drawDataUrlToCanvas(canvas, dataUrl) {
  const img = await new Promise((resolve, reject) => {
    const el = new Image();
    el.onload = () => resolve(el);
    el.onerror = () => reject(new Error('Không thể hiển thị ảnh từ server.'));
    el.src = dataUrl;
  });

  canvas.width = img.naturalWidth || img.width;
  canvas.height = img.naturalHeight || img.height;
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  ctx.clearRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(img, 0, 0);
  return { width: canvas.width, height: canvas.height };
}

// Dựng lưới thẻ hiển thị các kênh màu tách riêng trả về từ /api/convert
export function renderBase64ChannelGrid(container, channels) {
  container.innerHTML = '';
  for (const ch of channels) {
    const card = document.createElement('div');
    card.className = 'channel-card';

    const head = document.createElement('div');
    head.className = 'channel-card-head';
    head.innerHTML = `
      <span>${ch.label}</span>
      <span class="pill-badge small">${ch.badge}</span>
    `;

    const stage = document.createElement('div');
    stage.className = 'canvas-stage checkerboard';

    const img = document.createElement('img');
    img.src = ch.image;
    img.alt = ch.label;
    stage.appendChild(img);

    card.appendChild(head);
    card.appendChild(stage);
    container.appendChild(card);
  }
}

// Quy đổi tọa độ click chuột trên màn hình sang tọa độ pixel thực (x, y) và đọc (R, G, B, A)
export function readCanvasPixelAtEvent(canvas, event) {
  const rect = canvas.getBoundingClientRect();
  if (rect.width === 0 || rect.height === 0 || canvas.width === 0) return null;
  const x = Math.floor(((event.clientX - rect.left) / rect.width) * canvas.width);
  const y = Math.floor(((event.clientY - rect.top) / rect.height) * canvas.height);
  if (x < 0 || y < 0 || x >= canvas.width || y >= canvas.height) return null;

  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  const data = ctx.getImageData(x, y, 1, 1).data;
  return { x, y, r: data[0], g: data[1], b: data[2], a: data[3] };
}

