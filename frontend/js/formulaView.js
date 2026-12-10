/**
 * formulaView.js
 * Thẻ công thức toán học tương tác (Tab 1) có thay số trực tiếp theo điểm ảnh (Live Pixel Substitution),
 * cùng phần hiển thị công thức phân đoạn RGB & HSV trực tiếp (Tab 2).
 */

// Bảng định nghĩa công thức tổng quát cho từng mô hình màu (hiển thị ở cột trái Thẻ Công Thức)
const MODEL_FORMULAS = {
  rgb: {
    title: 'Công thức toán học: Mô hình RGB (Hệ màu cộng)',
    badge: 'RGB',
    equations: [
      "1. Chuẩn hóa (A > 0):  R' = R / 255,   G' = G / 255,   B' = B / 255",
      '2. Giữ nguyên 3 kênh gốc:  R, G, B ∈ [0, 255]',
      '3. Độ sáng tổng hợp (ITU-R BT.601):  Y_luma = round(0.299·R + 0.587·G + 0.114·B)',
    ],
    note: 'Trực quan hóa kênh dạng pha màu (R,0,0), (0,G,0), (0,0,B) hoặc mức xám (R,R,R).',
  },
  cmy: {
    title: 'Công thức toán học: Chuyển đổi RGB → CMY (Hệ màu trừ)',
    badge: 'RGB → CMY',
    equations: [
      "1. Chuẩn hóa (A > 0):  R' = R / 255,   G' = G / 255,   B' = B / 255",
      "2. Chuyển đổi hệ màu trừ:  C = 1 − R',   M = 1 − G',   Y = 1 − B'",
      '3. Mô phỏng mực in:  C→(255(1−C),255,255),  M→(255,255(1−M),255),  Y→(255,255,255(1−Y))',
    ],
    note: 'C, M, Y biểu diễn lượng mực hấp thụ các kênh R, G, B tương ứng trong miền [0%, 100%].',
  },
  cmyk: {
    title: 'Công thức toán học: Chuyển đổi RGB → CMYK (Hệ màu in ấn)',
    badge: 'RGB → CMYK',
    equations: [
      "1. Chuẩn hóa:  R' = R/255,  G' = G/255,  B' = B/255",
      "2. Kênh đen (Key):  K = 1 − max(R', G', B')",
      "3. Biên K = 1:  C = 0, M = 0, Y = 0  (tránh chia cho 0)",
      "   Nếu K < 1:  C = (1−R'−K)/(1−K),  M = (1−G'−K)/(1−K),  Y = (1−B'−K)/(1−K)",
      '4. Tổng độ phủ mực in:  TAC = (C + M + Y + K) × 100%  (cảnh báo nếu > 300%)',
    ],
    note: 'Bản kẽm K thay thế phần mực đen chung của C, M, Y giúp tiết kiệm mực và sắc nét vùng tối.',
  },
  hsv: {
    title: 'Công thức toán học: Chuyển đổi RGB → HSV (Cảm nhận thị giác)',
    badge: 'RGB → HSV',
    equations: [
      "1. Chuẩn hóa & Trung gian:  Cmax = max(R',G',B'),  Cmin = min(R',G',B'),  Δ = Cmax − Cmin",
      '2. Độ sáng (Value):  V = Cmax',
      '3. Độ bão hòa (Saturation):  S = 0 nếu Cmax = 0,  ngược lại  S = Δ / Cmax',
      "4. Sắc độ (Hue ∈ [0°, 360°)):\n   • Δ = 0 ⇒ H = 0°\n   • Cmax = R' ⇒ H = 60° × (((G' − B') / Δ) mod 6)\n   • Cmax = G' ⇒ H = 60° × ((B' − R') / Δ + 2)\n   • Cmax = B' ⇒ H = 60° × ((R' − G') / Δ + 4)",
    ],
    note: 'Trong Python, toán tử % 6 tự động đưa số âm về [0, 6) nên H luôn nằm trong [0°, 360°).',
  },
};

export class FormulaView {
  constructor() {
    this.titleEl = document.getElementById('formulaTitle');
    this.badgeEl = document.getElementById('formulaModelBadge');
    this.eqEl = document.getElementById('formulaEquations');
    this.subEl = document.getElementById('formulaSubstitution');
    this.segFormulaEl = document.getElementById('segFormulaCard');

    this.currentModel = 'rgb';
    this.lastPixel = null;
  }

  // Cập nhật cột trái (hệ phương trình) khi đổi mô hình và vẽ lại cột phải (thế số)
  renderModel(model, pixelDetail = this.lastPixel) {
    this.currentModel = model;
    if (pixelDetail) this.lastPixel = pixelDetail;

    const spec = MODEL_FORMULAS[model] || MODEL_FORMULAS.rgb;
    this.titleEl.textContent = spec.title;
    this.badgeEl.textContent = spec.badge;

    this.eqEl.innerHTML = `
      <div class="formula-section-title">Hệ phương trình chuyển đổi (Python Core)</div>
      ${spec.equations.map((eq) => `<div class="math-eq">${eq.replace(/\n/g, '<br/>')}</div>`).join('')}
      <div class="math-note">${spec.note}</div>
    `;

    this._renderSubstitution();
  }

  // Lưu dữ liệu pixel vừa soi từ Python và cập nhật ngay cột Thay số trực tiếp
  updatePixel(pixelDetail) {
    this.lastPixel = pixelDetail;
    this._renderSubstitution();
  }

  // Điền số liệu của điểm ảnh gần nhất vào 3 bước tính toán tương ứng với mô hình đang chọn
  _renderSubstitution() {
    const p = this.lastPixel;
    if (!p) {
      this.subEl.innerHTML = `
        <div class="formula-section-title">Thay số trực tiếp (Live Pixel Substitution)</div>
        <div class="math-note">Click vào một điểm ảnh bất kỳ trên ảnh gốc bên dưới để gửi (R, G, B) lên API Python <code>/api/inspect-pixel</code> và xem từng bước thế số trực tiếp.</div>
      `;
      return;
    }

    if (p.alpha === 0) {
      this.subEl.innerHTML = `
        <div class="formula-section-title">Thay số trực tiếp — Điểm ảnh (${p.x ?? '—'}, ${p.y ?? '—'})</div>
        <div class="sub-step">Alpha = 0 (Điểm ảnh trong suốt — được bỏ qua trong Histogram &amp; phân đoạn)</div>
      `;
      return;
    }

    const { r, g, b, luma } = p.rgb;
    const rn = p.normalized.r.toFixed(3);
    const gn = p.normalized.g.toFixed(3);
    const bn = p.normalized.b.toFixed(3);
    const coordStr = p.x !== null && p.y !== null ? `(${p.x}, ${p.y})` : '';

    let steps = [];
    if (this.currentModel === 'rgb') {
      steps = [
        `Đầu vào: R = ${r}, G = ${g}, B = ${b}`,
        `Chuẩn hóa: R' = ${r}/255 = ${rn},  G' = ${g}/255 = ${gn},  B' = ${b}/255 = ${bn}`,
        `Y_luma = round(0.299×${r} + 0.587×${g} + 0.114×${b}) = ${luma}`,
      ];
    } else if (this.currentModel === 'cmy') {
      steps = [
        `Chuẩn hóa: R' = ${rn},  G' = ${gn},  B' = ${bn}`,
        `C = 1 − ${rn} = ${p.cmy.raw.c.toFixed(3)} (${p.cmy.c}%)`,
        `M = 1 − ${gn} = ${p.cmy.raw.m.toFixed(3)} (${p.cmy.m}%)  |  Y = 1 − ${bn} = ${p.cmy.raw.y.toFixed(3)} (${p.cmy.y}%)`,
      ];
    } else if (this.currentModel === 'cmyk') {
      const ck = p.cmyk;
      if (ck.is_black_edge) {
        steps = [
          `Chuẩn hóa: R' = 0, G' = 0, B' = 0`,
          `K = 1 − max(0, 0, 0) = 1.000 (100%) → Trường hợp biên K = 1`,
          `C = 0%, M = 0%, Y = 0%, K = 100%  |  TAC = 100%`,
        ];
      } else {
        steps = [
          `Chuẩn hóa: R' = ${rn}, G' = ${gn}, B' = ${bn}  ⇒  K = 1 − max = ${ck.raw.k.toFixed(3)} (${ck.k}%),  1−K = ${ck.denom.toFixed(3)}`,
          `C = (1−${rn}−${ck.raw.k.toFixed(3)})/${ck.denom.toFixed(3)} = ${ck.c}%  |  M = ${ck.m}%  |  Y = ${ck.y}%`,
          `Kết quả: CMYK(${ck.c}%, ${ck.m}%, ${ck.y}%, ${ck.k}%)  ·  TAC = ${ck.tac}%`,
        ];
      }
    } else {
      const hv = p.hsv;
      steps = [
        `Cmax = ${hv.c_max.toFixed(3)},  Cmin = ${hv.c_min.toFixed(3)},  Δ = ${hv.delta.toFixed(3)}`,
        `V = Cmax = ${hv.v}%   |   S = ${hv.c_max > 0 ? `${hv.delta.toFixed(3)} / ${hv.c_max.toFixed(3)}` : '0'} = ${hv.s}%`,
        `Nhánh ${hv.hue_branch}:  H = ${hv.hue_formula}`,
      ];
    }

    this.subEl.innerHTML = `
      <div class="sub-header">
        <span class="formula-section-title" style="margin:0">Thay số trực tiếp ${coordStr}</span>
        <span class="swatch-inline">
          <span class="color-swatch" style="width:16px;height:16px;background:${p.hex}"></span>
          <span class="mono-text">RGB(${r}, ${g}, ${b}) · ${p.hex}</span>
        </span>
      </div>
      ${steps
        .map((st, idx) => `<div class="sub-step ${idx === steps.length - 1 ? 'sub-result' : ''}">${st}</div>`)
        .join('')}
    `;
  }

  // Hiển thị biểu thức điều kiện ngưỡng RGB và HSV (tự đổi ký hiệu khi Hue quay vòng 0°/360°) ở Tab 2
  renderSegmentationFormulas(rgbBounds, hsvBounds) {
    const isWrap = hsvBounds.hMin > hsvBounds.hMax;
    const hueCond = isWrap
      ? `(H ≥ ${hsvBounds.hMin}° ∨ H ≤ ${hsvBounds.hMax}°) [Vòng tròn 0°/360°]`
      : `H ∈ [${hsvBounds.hMin}°, ${hsvBounds.hMax}°]`;

    this.segFormulaEl.innerHTML = `
      <div class="math-eq" style="margin:0">
        <strong>Điều kiện RGB:</strong> M_RGB = 255 ⇔ R ∈ [${rgbBounds.rMin}, ${rgbBounds.rMax}] ∧ G ∈ [${rgbBounds.gMin}, ${rgbBounds.gMax}] ∧ B ∈ [${rgbBounds.bMin}, ${rgbBounds.bMax}]
      </div>
      <div class="math-eq" style="margin:0">
        <strong>Điều kiện HSV:</strong> M_HSV = 255 ⇔ ${hueCond} ∧ S ∈ [${hsvBounds.sMin}%, ${hsvBounds.sMax}%] ∧ V ∈ [${hsvBounds.vMin}%, ${hsvBounds.vMax}%]
      </div>
    `;
  }
}

