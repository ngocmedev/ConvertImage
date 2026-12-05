# Color Studio — Chuyển đổi, Phân tích & Phân đoạn ảnh màu (RGB · CMY · CMYK · HSV)

Ứng dụng web **Color Studio** phục vụ học tập và thực nghiệm Xử lý ảnh số & Thị giác máy tính: chuyển đổi không gian màu **100% thuần toán học bằng Python/NumPy** (không dùng `cv2.cvtColor` hay `cv2.inRange`), trực quan hóa kênh màu, thế số trực tiếp vào công thức, vẽ biểu đồ Histogram thủ công trên Canvas 2D và so sánh định lượng phân đoạn ảnh theo ngưỡng màu giữa **RGB** và **HSV**.

---

## Tính năng chính

### 1. Chuyển đổi không gian màu, Công thức & Phân tích (Tab 1)
- Nạp ảnh linh hoạt từ **5 ảnh mẫu chuẩn**, tải ảnh từ máy (`PNG`, `JPEG`, `WebP`) hoặc kéo thả trực tiếp.
- Chuyển đổi và tách kênh 4 mô hình màu với 2 chế độ hiển thị (**Pha màu / Mực** và **Mức xám**):
  - **RGB**: R, G, B + Độ sáng Luma (`ITU-R BT.601`).
  - **CMY**: C, M, Y (hệ màu trừ).
  - **CMYK**: 4 bản kẽm C, M, Y, K + **Heatmap cảnh báo tổng độ phủ mực in (`TAC > 300%`)**.
  - **HSV**: Sắc độ Hue (`0°–359°`), Độ bão hòa Saturation (`0–100%`), Độ sáng Value (`0–100%`).
- **Thẻ Công thức toán học tương tác & Ống hút màu (Eyedropper):** Click vào điểm ảnh bất kỳ trên ảnh gốc để soi đồng thời 4 hệ màu và xem từng bước thế số trực tiếp (*Live Pixel Substitution*).
- **Biểu đồ Histogram Canvas 2D:** Tự vẽ thủ công, hỗ trợ thang **Linear / Log**, bật/tắt kênh và tooltip khi di chuột.
- **Thống kê & Nhận xét tự động:** Tính `Min`, `Max`, `Mean`, `Median` (qua CDF), `StdDev`, `Shannon Entropy` trong độ phức tạp $O(K)$, kèm 5 nhận xét tự động (phơi sáng, sắc độ chủ đạo, độ tương phản, ám màu, cảnh báo TAC). Loại trừ hoàn toàn pixel trong suốt (`alpha == 0`).

### 2. Phân đoạn theo ngưỡng màu RGB vs HSV (Tab 2)
- Chấm màu mục tiêu trên ảnh để tự động gợi ý bộ ngưỡng **RGB** và **HSV** tương đương.
- Tinh chỉnh qua 12 thanh trượt (có debounce `110 ms`), hỗ trợ **Hue quay vòng qua mốc `0°/360°`** khi `hMin > hMax` (phù hợp vùng màu đỏ).
- 3 chế độ hiển thị: **Binary Mask**, **Áp Mask** và **Overlay**.
- Hỗ trợ nạp **Mặt nạ chuẩn (Ground Truth — GT)** từ ảnh mẫu hoặc tệp tải lên để tính `GT IoU`, `GT Dice (F1)`, `Precision`, `Recall`, cùng `Cross-IoU`, tỉ lệ nhiễu rời rạc (lân cận 8 hướng) và bản đồ sai khác **Diff Map**.

### 3. So sánh hàng loạt trên tập ảnh & Xuất báo cáo (Tab 3)
- Chạy đồng thời bộ ngưỡng RGB/HSV hiện tại trên 5 ảnh mẫu chuẩn (tự động ghép GT cho mẫu bóng đổ) hoặc nhiều ảnh tải lên.
- Hiển thị bảng tổng hợp định lượng, ma trận đối chiếu 4 cột (*Ảnh gốc | Mask RGB | Mask HSV | Diff Map*) và xuất báo cáo **CSV** (UTF-8 BOM tương thích Excel) hoặc **JSON**.

---

## Công nghệ sử dụng

| Thành phần | Công nghệ / Thư viện | Vai trò |
| :--- | :--- | :--- |
| **Backend** | Python 3.11+, FastAPI (`>= 0.110.0`), Uvicorn (`>= 0.29.0`) | Máy chủ REST API và phục vụ tệp tĩnh frontend. |
| **Tính toán lõi** | NumPy (`>= 1.26.0`) | Vector hóa phép toán chuyển đổi màu, đếm bin Histogram, phân đoạn và đánh giá định lượng. |
| **Đọc / Ghi ảnh** | Pillow (`>= 10.0.0`) | Chỉ sử dụng để giải mã ảnh sang mảng RGBA `uint8` và mã hóa kết quả sang PNG Base64. |
| **Upload Multipart** | `python-multipart` (`>= 0.0.9`) | Hỗ trợ nhận tệp ảnh tải lên qua `FormData`. |
| **Kiểm thử** | Pytest (`>= 8.0.0`) | Kiểm thử đơn vị xác minh độ chính xác toán học (10 ca kiểm thử). |
| **Frontend** | HTML5, CSS3 (*iOS Glassmorphism*), JavaScript (ES Modules), Canvas 2D | Giao diện nhẹ không dùng framework ngoài, tự vẽ Histogram và bắt tọa độ pixel. |

---

## Cấu trúc thư mục

```text
Convert8bit/
├── backend/
│   ├── app.py                 # Máy chủ FastAPI & 4 REST API endpoints
│   ├── requirements.txt       # Danh sách thư viện Python
│   ├── core/
│   │   ├── image_io.py        # Giải mã / mã hóa RGBA <-> Base64 PNG
│   │   ├── converters.py      # Chuyển đổi RGB/CMY/CMYK/HSV & tách kênh
│   │   ├── histogram.py       # Đếm tần suất bin (loại trừ alpha = 0)
│   │   ├── analytics.py       # Thống kê O(K) & 5 nhận xét tự động
│   │   ├── segmentation.py    # Phân đoạn RGB, HSV vòng tròn & 3 chế độ xem
│   │   └── evaluation.py      # Cross-IoU, GT IoU/Dice, nhiễu 8 hướng, Diff Map
│   └── tests/
│       └── test_math.py       # 10 unit tests bằng pytest
├── frontend/
│   ├── index.html             # Giao diện 3 tab
│   ├── css/styles.css         # Bảng kiểu Glassmorphism
│   └── js/
│       ├── api.js             # Gọi REST API tới backend
│       ├── canvasManager.js   # Vẽ ảnh Base64 & đọc pixel click
│       ├── formulaView.js     # Thẻ công thức & thế số trực tiếp
│       ├── histogramView.js   # Vẽ Histogram Canvas 2D thủ công
│       └── main.js            # Điều phối trạng thái & xuất CSV/JSON
├── sample-dataset/            # 5 ảnh mẫu chuẩn (720x540) + 1 ảnh GT cho Mẫu 2
└── README.md
```

---

## Hướng dẫn cài đặt và sử dụng

### Bước 1: Cài đặt thư viện phụ thuộc
Mở terminal tại thư mục gốc dự án (`Convert8bit`) và chạy:

```powershell
pip install -r backend\requirements.txt
```

### Bước 2: Khởi chạy máy chủ
Chạy ứng dụng FastAPI từ thư mục gốc dự án:

```powershell
python backend\app.py
```

Hoặc chạy trực tiếp bằng `uvicorn`:

```powershell
uvicorn backend.app:app --host 127.0.0.1 --port 8008 --reload
```

### Bước 3: Mở ứng dụng trên trình duyệt
Truy cập địa chỉ:

```text
http://127.0.0.1:8008
```

- **Tab 1 (Chuyển đổi & Công thức):** Chọn ảnh mẫu hoặc tải ảnh lên → chuyển đổi giữa `RGB / CMY / CMYK / HSV` → click trực tiếp lên ảnh gốc để xem thế số vào công thức.
- **Tab 2 (Phân đoạn RGB vs HSV):** Bấm **Chọn màu mục tiêu trên ảnh** hoặc kéo 12 thanh trượt → đổi chế độ xem (`Binary Mask / Áp Mask / Overlay`) → bấm **Nạp Ground Truth mẫu** (hoặc tải file GT) để xem điểm `GT IoU / Dice / Recall`.
- **Tab 3 (So sánh tập ảnh):** Bấm **Nạp 5 ảnh mẫu chuẩn** (hoặc tải nhiều ảnh) → xem ma trận đối chiếu và bấm **Xuất CSV** / **Xuất JSON** để tải báo cáo.

---

## Các REST API chính

| Endpoint | Phương thức | Mô tả |
| :--- | :---: | :--- |
| `/api/convert` | `POST` | Chuyển đổi mô hình màu, tách kênh, tính Histogram và phân tích thống kê. |
| `/api/inspect-pixel` | `POST` | Soi 1 điểm ảnh qua 4 hệ màu, trả về bước thế số và gợi ý ngưỡng RGB/HSV. |
| `/api/segment` | `POST` | Phân đoạn song song RGB & HSV, tính chỉ số đánh giá (kèm GT nếu có) và dựng Diff Map. |
| `/api/batch-compare` | `POST` | Chạy đánh giá hàng loạt trên tập ảnh và tạo sẵn dữ liệu CSV. |

---

## Chạy kiểm thử đơn vị (Unit Tests)

Để xác minh toàn bộ lõi chuyển đổi toán học, xử lý biên `K = 1`, Hue vòng tròn, loại trừ `alpha = 0` và các chỉ số đánh giá:

```powershell
python -m pytest backend\tests\test_math.py -v
```

