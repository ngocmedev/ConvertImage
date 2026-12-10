/**
 * histogramView.js
 * Bộ vẽ Histogram 2D thủ công hoàn toàn bằng Canvas từ mảng tần suất JSON của Python.
 * Không dùng thư viện vẽ biểu đồ ngoài (không Chart.js / matplotlib).
 */

// Cấu hình nhãn, màu nét vẽ, màu nền phủ và đơn vị cho từng kênh trong 4 không gian màu
const CHANNEL_META = {
  rgb: [
    { key: 'r', label: 'Red', color: '#FF3B30', fill: 'rgba(255, 59, 48, 0.24)', unit: '' },
    { key: 'g', label: 'Green', color: '#34C759', fill: 'rgba(52, 199, 89, 0.24)', unit: '' },
    { key: 'b', label: 'Blue', color: '#007AFF', fill: 'rgba(0, 122, 255, 0.24)', unit: '' },
    { key: 'luma', label: 'Luma', color: '#6E6E73', fill: 'rgba(110, 110, 115, 0.16)', unit: '' },
  ],
  cmy: [
    { key: 'c', label: 'Cyan', color: '#00A8C6', fill: 'rgba(0, 168, 198, 0.24)', unit: '%' },
    { key: 'm', label: 'Magenta', color: '#D63384', fill: 'rgba(214, 51, 132, 0.24)', unit: '%' },
    { key: 'y', label: 'Yellow', color: '#D4A017', fill: 'rgba(212, 160, 23, 0.24)', unit: '%' },
  ],
  cmyk: [
    { key: 'c', label: 'Cyan', color: '#00A8C6', fill: 'rgba(0, 168, 198, 0.22)', unit: '%' },
    { key: 'm', label: 'Magenta', color: '#D63384', fill: 'rgba(214, 51, 132, 0.22)', unit: '%' },
    { key: 'y', label: 'Yellow', color: '#D4A017', fill: 'rgba(212, 160, 23, 0.22)', unit: '%' },
    { key: 'k', label: 'Black (K)', color: '#1D1D1F', fill: 'rgba(29, 29, 31, 0.16)', unit: '%' },
  ],
  hsv: [
    { key: 'h', label: 'Hue (0°–359°)', color: '#FF3B30', fill: 'rgba(255, 59, 48, 0.25)', unit: '°' },
    { key: 's', label: 'Saturation (%)', color: '#007AFF', fill: 'rgba(0, 122, 255, 0.22)', unit: '%' },
    { key: 'v', label: 'Value (%)', color: '#5856D6', fill: 'rgba(88, 86, 214, 0.22)', unit: '%' },
  ],
};

// Chuyển góc sắc độ Hue (0°..359°) sang màu CSS rgb(...) để tô từng cột quang phổ trên biểu đồ Hue
function hueToCss(h) {
  const hh = ((h % 360) + 360) % 360;
  const c = 0.92 * 0.92;
  const x = c * (1 - Math.abs(((hh / 60) % 2) - 1));
  const m = 0.92 - c;
  let r = 0, g = 0, b = 0;
  if (hh < 60) [r, g, b] = [c, x, 0];
  else if (hh < 120) [r, g, b] = [x, c, 0];
  else if (hh < 180) [r, g, b] = [0, c, x];
  else if (hh < 240) [r, g, b] = [0, x, c];
  else if (hh < 300) [r, g, b] = [x, 0, c];
  else [r, g, b] = [c, 0, x];
  return `rgb(${Math.round((r + m) * 255)},${Math.round((g + m) * 255)},${Math.round((b + m) * 255)})`;
}

export class HistogramView {
  constructor(canvas, togglesEl, tooltipEl) {
    this.canvas = canvas;
    this.ctx = canvas.getContext('2d');
    this.togglesEl = togglesEl;
    this.tooltipEl = tooltipEl;

    this.histData = null;
    this.colorSpace = 'rgb';
    this.scaleMode = 'linear';
    this.activeChannels = new Set(['r', 'g', 'b']);
    this.hoverRatio = null;
    this.pad = { top: 14, right: 12, bottom: 26, left: 42 };
    this._bindEvents();
  }

  // Gắn sự kiện di chuột trên Canvas để tính tỉ lệ vị trí ngang (hoverRatio) và hiện tooltip
  _bindEvents() {
    this.canvas.addEventListener('mousemove', (e) => {
      const rect = this.canvas.getBoundingClientRect();
      const rel = (e.clientX - rect.left - this.pad.left) / (rect.width - this.pad.left - this.pad.right);
      if (rel >= 0 && rel <= 1) {
        this.hoverRatio = rel;
        this.render();
      } else {
        this.hoverRatio = null;
        this.tooltipEl.classList.add('hidden');
        this.render();
      }
    });

    this.canvas.addEventListener('mouseleave', () => {
      this.hoverRatio = null;
      this.tooltipEl.classList.add('hidden');
      this.render();
    });
  }

  // Nạp dữ liệu bins mới từ Python và đồng bộ lại các chip chọn kênh nếu đổi không gian màu
  setData(histData, colorSpace) {
    this.histData = histData;
    if (this.colorSpace !== colorSpace) {
      this.colorSpace = colorSpace;
      this._resetDefaultChannels();
    }
    this._renderToggles();
    this.render();
  }

  // Chuyển sang không gian màu mới, đặt lại tập kênh mặc định và vẽ lại chip + biểu đồ
  setColorSpace(colorSpace) {
    this.colorSpace = colorSpace;
    this._resetDefaultChannels();
    this._renderToggles();
    this.render();
  }

  // Đổi thang đo trục tung giữa 'linear' (giá trị thật) và 'log' (ln(1 + count))
  setScaleMode(mode) {
    this.scaleMode = mode;
    this.render();
  }

  // Chọn sẵn các kênh hiển thị mặc định cho từng hệ màu (HSV tách riêng Hue vì khác đơn vị độ/%)
  _resetDefaultChannels() {
    if (this.colorSpace === 'rgb') this.activeChannels = new Set(['r', 'g', 'b']);
    else if (this.colorSpace === 'cmy') this.activeChannels = new Set(['c', 'm', 'y']);
    else if (this.colorSpace === 'cmyk') this.activeChannels = new Set(['c', 'm', 'y', 'k']);
    else this.activeChannels = new Set(['h']);
  }

  // Dựng các nút chip bật/tắt kênh màu phía trên biểu đồ (giữ tối thiểu 1 kênh luôn bật)
  _renderToggles() {
    const defs = CHANNEL_META[this.colorSpace] || [];
    this.togglesEl.innerHTML = '';

    for (const def of defs) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `channel-chip ${this.activeChannels.has(def.key) ? 'active' : ''}`;
      btn.innerHTML = `<span class="chip-dot" style="background:${def.color}"></span>${def.label}`;
      btn.addEventListener('click', () => {
        if (this.colorSpace === 'hsv') {
          if (def.key === 'h') this.activeChannels = new Set(['h']);
          else {
            this.activeChannels.delete('h');
            if (this.activeChannels.has(def.key)) {
              if (this.activeChannels.size > 1) this.activeChannels.delete(def.key);
            } else {
              this.activeChannels.add(def.key);
            }
          }
        } else if (this.activeChannels.has(def.key)) {
          if (this.activeChannels.size > 1) this.activeChannels.delete(def.key);
        } else {
          this.activeChannels.add(def.key);
        }
        this._renderToggles();
        this.render();
      });
      this.togglesEl.appendChild(btn);
    }
  }

  // Vẽ toàn bộ biểu đồ Histogram trên Canvas 2D (hỗ trợ DPI cao, thang Linear/Log, cột màu Hue và tooltip)
  render() {
    // [Bước 1] Cân chỉnh độ phân giải Canvas theo devicePixelRatio để nét vẽ sắc nét trên màn hình Retina/4K
    const dpr = window.devicePixelRatio || 1;
    const cssW = this.canvas.clientWidth || 440;
    const cssH = this.canvas.clientHeight || 210;
    if (this.canvas.width !== Math.round(cssW * dpr) || this.canvas.height !== Math.round(cssH * dpr)) {
      this.canvas.width = Math.round(cssW * dpr);
      this.canvas.height = Math.round(cssH * dpr);
    }

    const ctx = this.ctx;
    ctx.save();
    ctx.scale(dpr, dpr);
    ctx.clearRect(0, 0, cssW, cssH);

    const { top, right, bottom, left } = this.pad;
    const plotW = cssW - left - right;
    const plotH = cssH - top - bottom;

    // [Bước 2] Vẽ 5 đường lưới ngang mờ làm mốc tham chiếu trục tung
    ctx.strokeStyle = 'rgba(29, 29, 31, 0.08)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= 4; i++) {
      const y = top + (plotH * i) / 4;
      ctx.beginPath();
      ctx.moveTo(left, y);
      ctx.lineTo(left + plotW, y);
      ctx.stroke();
    }

    if (!this.histData || this.histData.validPixels === 0) {
      ctx.restore();
      return;
    }

    const spaceBins = this.histData[this.colorSpace];
    const defs = (CHANNEL_META[this.colorSpace] || []).filter((d) => this.activeChannels.has(d.key));
    if (defs.length === 0) {
      ctx.restore();
      return;
    }

    // [Bước 3] Áp dụng thang Linear hoặc Log ln(1 + c) và tìm đỉnh globalMax để co giãn chiều cao trục tung
    let globalMax = 0;
    const series = defs.map((def) => {
      const raw = spaceBins[def.key];
      const values = raw.map((c) => (this.scaleMode === 'log' ? Math.log(1 + c) : c));
      for (const v of values) if (v > globalMax) globalMax = v;
      return { def, raw, values };
    });
    if (globalMax <= 0) globalMax = 1;

    const binCount = series[0].raw.length;

    // [Bước 4] Vẽ dữ liệu: nếu là kênh Hue vẽ 360 cột quang phổ, các kênh khác vẽ đường cong tô nền bán trong suốt
    if (this.colorSpace === 'hsv' && defs.length === 1 && defs[0].key === 'h') {
      const vals = series[0].values;
      const barW = Math.max(1, plotW / 360);
      for (let h = 0; h < 360; h++) {
        const barH = (vals[h] / globalMax) * plotH;
        if (barH <= 0) continue;
        ctx.fillStyle = hueToCss(h);
        ctx.fillRect(left + (h / 360) * plotW, top + plotH - barH, barW + 0.4, barH);
      }
    } else {
      for (const s of series) {
        const vals = s.values;
        const n = vals.length;
        ctx.beginPath();
        ctx.moveTo(left, top + plotH);
        for (let k = 0; k < n; k++) {
          const x = left + (k / (n - 1)) * plotW;
          const y = top + plotH - (vals[k] / globalMax) * plotH;
          ctx.lineTo(x, y);
        }
        ctx.lineTo(left + plotW, top + plotH);
        ctx.closePath();
        ctx.fillStyle = s.def.fill;
        ctx.fill();

        ctx.beginPath();
        for (let k = 0; k < n; k++) {
          const x = left + (k / (n - 1)) * plotW;
          const y = top + plotH - (vals[k] / globalMax) * plotH;
          if (k === 0) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
        ctx.strokeStyle = s.def.color;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
    }

    // [Bước 5] Vẽ nhãn giá trị cho trục tung (số lượng pixel) và trục hoành (5 mốc 0%, 25%, 50%, 75%, 100%)
    ctx.fillStyle = '#6E6E73';
    ctx.font = '10.5px -apple-system, sans-serif';
    ctx.textAlign = 'right';
    ctx.textBaseline = 'middle';
    const yTop = this.scaleMode === 'log'
      ? `ln(${Math.round(Math.expm1(globalMax))})`
      : this._fmt(globalMax);
    ctx.fillText(yTop, left - 6, top + 4);
    ctx.fillText(this.scaleMode === 'log' ? 'log' : this._fmt(globalMax / 2), left - 6, top + plotH / 2);
    ctx.fillText('0', left - 6, top + plotH);

    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const unit = defs[0].unit;
    const maxTick = binCount - 1;
    for (const t of [0, Math.round(maxTick * 0.25), Math.round(maxTick * 0.5), Math.round(maxTick * 0.75), maxTick]) {
      ctx.fillText(`${t}${unit}`, left + (t / maxTick) * plotW, top + plotH + 7);
    }

    // [Bước 6] Khi di chuột: vẽ đường dóng nét đứt dọc và cập nhật tooltip số lượng + tỉ lệ % tại mức binIdx
    if (this.hoverRatio !== null) {
      const binIdx = Math.min(binCount - 1, Math.max(0, Math.round(this.hoverRatio * (binCount - 1))));
      const hx = left + (binIdx / (binCount - 1)) * plotW;
      ctx.strokeStyle = 'rgba(0, 122, 255, 0.75)';
      ctx.lineWidth = 1;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(hx, top);
      ctx.lineTo(hx, top + plotH);
      ctx.stroke();
      ctx.setLineDash([]);

      const total = this.histData.validPixels;
      const lines = [`<strong>Mức ${binIdx}${unit}</strong>`];
      for (const s of series) {
        const cnt = s.raw[binIdx];
        lines.push(
          `<span style="color:${s.def.color}">●</span> ${s.def.label}: ${cnt.toLocaleString('vi-VN')} (${((cnt / total) * 100).toFixed(2)}%)`
        );
      }
      this.tooltipEl.innerHTML = lines.join('<br/>');
      this.tooltipEl.classList.remove('hidden');
    }

    ctx.restore();
  }

  // Định dạng rút gọn số lượng pixel trên trục tung (vd: 1500 -> 1.5k, 1200000 -> 1.2M)
  _fmt(n) {
    if (n >= 1000000) return `${(n / 1000000).toFixed(1)}M`;
    if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
    return `${Math.round(n)}`;
  }
}

