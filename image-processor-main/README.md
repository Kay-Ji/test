# 🖼️ DSP Image Studio - Trình Chỉnh Sửa & Xử Lý Ảnh Kỹ Thuật Số

## Đếm và tách đồng xu

Trong tab Phân đoạn, chọn **Đếm đồng xu rời**, tải ảnh chụp từ trên xuống rồi bấm **Thực hiện Phân Đoạn**. Ảnh nên có nền trơn và các đồng xu cách nhau. Kết quả gồm ảnh đánh số và nút tải PNG riêng cho từng vật được nhận diện.

Chế độ này lọc trung vị, phân ngưỡng Otsu rồi dùng màu chiếm đa số ở viền ảnh để xác định nền. Sau khi lọc theo diện tích, chương trình giữ các vùng gần tròn dựa trên độ tròn và tỷ lệ hai cạnh của khung bao. Vật tròn khác cũng có thể được đếm là xu.


Ứng dụng web xử lý và chỉnh sửa ảnh số hoàn chỉnh (Digital Image Processing & DSP Studio) được xây dựng trên nền tảng **FastAPI**, **OpenCV**, **NumPy**, cùng giao diện web hiện đại (Dark Theme) tối ưu cho việc thực hành và ứng dụng các thuật toán xử lý ảnh kinh điển và nâng cao.

---

## 🚀 Hướng Dẫn Khởi Chạy

### Cách 1: Chạy nhanh bằng tệp batch (Khuyên dùng trên Windows)
Click đúp vào tệp:
```text
run.bat
```
Tệp sẽ tự động nhận diện môi trường ảo `venv`, kiểm tra thư viện và khởi động trình duyệt tại: `http://127.0.0.1:8000`

### Cách 2: Chạy lệnh trực tiếp bằng Terminal / PowerShell
```powershell
# Sử dụng môi trường ảo đã được cấu hình sẵn:
.\venv\Scripts\python.exe main.py
```
hoặc kích hoạt môi trường ảo rồi chạy:
```powershell
.\venv\Scripts\activate
python main.py
```

---

## 🌟 Các Tính Năng & Thuật Toán Xử Lý Ảnh Đã Hoàn Thành

### 1. Luồng Làm Việc & Trải Nghiệm Người Dùng (Workflow)
- **Chuỗi chỉnh sửa liên tiếp (Continuous Pipeline)**: Nút `🔄 Tiếp tục sửa kết quả này` cho phép lấy kết quả của bước trước làm đầu vào cho bước tiếp theo (ví dụ: *Nắn thẳng* ➜ *Cắt xén* ➜ *Tăng sáng/Màu* ➜ *Lọc làm nét* ➜ *Phân đoạn*).
- **Hoàn tác & Làm lại (Undo / Redo)**: Hỗ trợ quay lại các bước chỉnh sửa trước đó.
- **Tải ảnh linh hoạt**: Kéo & thả (Drag and drop), dán ảnh trực tiếp từ clipboard (`Ctrl + V`), hoặc chọn nhanh các **Ảnh mẫu có sẵn** (Đồ họa, Tài liệu nghiêng, Phân đoạn đồng xu).
- **So sánh Trước / Sau**:
  - Chế độ **Song song** (Side-by-side).
  - Chế độ **So sánh trượt** (Split comparison slider tương tác trực tiếp).
  - Chế độ **Chỉ xem kết quả** / **Xem ảnh gốc**.
- **Biểu đồ Histogram trực quan**: Vẽ phân bố mức xám (Grayscale) và các kênh màu Đỏ (R), Lục (G), Lam (B) tức thì trên Canvas.
- **Xuất ảnh đa định dạng**: Hỗ trợ tải về ảnh dưới định dạng **PNG** (giữ trong suốt RGBA), **JPG** (chất lượng cao), hoặc **WEBP**.

---

### 2. Tăng Cường Chất Lượng & Màu Sắc (Enhance & Color)
- **Ánh sáng & Tương phản**:
  - Độ sáng (Brightness) & Độ tương phản (Contrast) qua hàm `convertScaleAbs`.
  - Biến đổi phi tuyến **Gamma Correction** ($s = c \cdot r^\gamma$).
  - **Cân bằng lược đồ xám toàn cục (Histogram Equalization)** trên không gian màu YCrCb.
  - **Tương phản thích nghi cục bộ CLAHE** (Contrast Limited Adaptive Histogram Equalization).
- **Màu sắc & Cân bằng trắng**:
  - Điều chỉnh bão hòa (Saturation) và góc xoay sắc độ (Hue Shift) trên không gian màu HSV.
  - Cân bằng trắng tự động bằng thuật toán **Gray-World**.
  - Tinh chỉnh nhiệt độ màu (Warmth: Ấm / Lạnh) và sắc thái (Tint: Lục / Tím).
- **Khử nhiễu & Làm sắc nét**:
  - Lọc khử nhiễu màu **Non-Local Means Denoising** (`fastNlMeansDenoisingColored`).
  - Làm nét ảnh **Unsharp Masking** (kết hợp Gaussian Blur và AddWeighted).
  - Hiệu ứng nổi khối chi tiết **HDR Detail Enhancement** (`detailEnhance`).
  - Phóng to ảnh chất lượng cao **Upscaling** bằng thuật toán nội suy Lanczos 8x8.

---

### 3. Bộ Lọc Không Gian & Miền Tần Số FFT (Filters & DSP Core)
- **Bộ lọc làm mịn trong miền không gian**:
  - **Gaussian Blur**: Làm mờ Gauss với kích thước cửa sổ $k \times k$ và độ lệch chuẩn $\sigma$.
  - **Median Filter**: Lọc trung vị, loại bỏ triệt để nhiễu muối tiêu (salt-and-pepper) mà vẫn bảo toàn biên.
  - **Box Blur**: Lọc trung bình ô.
  - **Bilateral Filter**: Lọc song phương làm mịn bề mặt da/vật thể nhưng giữ sắc nét viền cạnh.
- **Bộ lọc phát hiện biên cạnh (Edge Detection)**:
  - **Canny Edge Detection**: Thuật toán tách biên tối ưu với 2 ngưỡng phân kỳ (hysteresis thresholding).
  - **Sobel Filter**: Đạo hàm bậc nhất theo hướng ngang ($S_x$), hướng dọc ($S_y$) và biên độ gradient ($G = \sqrt{S_x^2 + S_y^2}$).
  - **Laplacian Filter**: Toán tử đạo hàm bậc hai phát hiện biên đẳng hướng.
- **Hiệu ứng phong cách**:
  - Chạm nổi 3D (**Emboss**).
  - Phác thảo chì trắng đen (**Pencil Sketch**) & Phác thảo chì màu.
  - Phong cách tranh vẽ hoạt hình (**Cartoon Stylization**).
  - Ảnh cổ điển (**Sepia**), Đảo màu âm bản (**Negative**), Phân ngưỡng nhị phân (**Binary Threshold**).
- **Bộ lọc trong miền tần số (2D Discrete Fourier Transform - FFT2 / IFFT2)**:
  - Hiển thị trực tiếp **Phổ biên độ 2D Fourier** ($|F(u, v)|$ với log scale và `fftshift`).
  - **Bộ lọc thông thấp (Low-pass Filters)**: Ideal Low-pass, Gaussian Low-pass, Butterworth Low-pass (bậc $n$).
  - **Bộ lọc thông cao (High-pass Filters)**: Ideal High-pass, Gaussian High-pass, Butterworth High-pass.
  - Tùy chỉnh bán kính tần số cắt $D_0$.

---

### 4. Biến Đổi Hình Học & Cắt Ghép (Transform & Geometry)
- **Nắn thẳng tự động**: Phát hiện độ nghiêng trang tài liệu/ảnh chụp bằng biến đổi **Hough Lines Transform** (`HoughLines`) và tự động xoay bù góc.
- **Xoay ảnh**: Xoay góc tự do (-180° đến +180°) tự động mở rộng viền ảnh (bounding box expansion), xoay nhanh 90° CW, 90° CCW, 180°.
- **Lật đối xứng**: Lật ngang (Horizontal Flip), Lật dọc (Vertical Flip).
- **Dịch chuyển**: Dịch tọa độ X, Y theo pixel (`warpAffine`).
- **Biến dạng xiên (Shear / Skew)**: Kéo xiên ảnh theo trục ngang hoặc trục dọc.
- **Cắt xén (Crop)**:
  - Tự động cắt bỏ viền trắng/đen thừa (**Auto-Crop** dựa trên Contour & Otsu).
  - Cắt xén theo tọa độ và kích thước tùy chỉnh ($X, Y, W, H$).
- **Thay đổi kích thước (Resize)**: Thu phóng theo tỉ lệ phần trăm (%) với nội suy diện tích `INTER_AREA` hoặc bậc ba `INTER_CUBIC`.

---

### 5. Phân Đoạn Ảnh & Tách Đối Tượng (Segmentation & Object Cutout)
- **Thuật toán phân đoạn nhị phân**:
  - **Ngưỡng thích nghi Gaussian (Adaptive Gaussian Threshold)** với Block Size và hằng số $C$.
  - **Ngưỡng thích nghi Trung bình (Adaptive Mean Threshold)**.
  - **Ngưỡng toàn cục tự động Otsu (Otsu Threshold)**.
  - **Tách theo dải màu sắc HSV (Color Range)**: Hỗ trợ chọn dải Hue, Saturation, Value hoặc các preset màu (Xanh lá, Xanh dương, Đỏ/Cam, Vàng).
- **Xử lý hình thái học (Morphology)**:
  - Phép Mở (**Open**: Erode ➜ Dilate) khử chấm nhiễu nhỏ.
  - Phép Đóng (**Close**: Dilate ➜ Erode) lấp đầy các khoảng trống rỗng trong vật thể.
  - Phép Co (**Erode**) & Phép Giãn (**Dilate**).
- **Bóc tách vật thể & Xóa phông nền**:
  - Tách nền trong suốt (**Transparent PNG** với kênh Alpha RGBA).
  - Tìm đường bao (**Contours**), tính diện tích (Area), chu vi (Perimeter), tỷ lệ khung hình.
  - Đánh số và vẽ bounding box trực tiếp lên ảnh.
  - **Thư viện cắt rời từng vật thể**: Xuất từng vật thể ra ảnh PNG nền trong suốt riêng biệt kèm nút tải nhanh.

---

## 📁 Cấu Trúc Dự Án

```
image-processor/
│── main.py              # Backend FastAPI, định nghĩa toàn bộ API và giải thuật DSP/OpenCV
│── requirements.txt     # Danh sách thư viện Python phụ thuộc
│── run.bat              # Script khởi động nhanh máy chủ và mở trình duyệt web
│── README.md            # Tài liệu hướng dẫn sử dụng và thuyết minh giải thuật
│
├── static/
│   ├── app.js           # Xử lý tương tác giao diện, gọi API, quản lý lịch sử Undo/Redo
│   ├── style.css        # Thiết kế giao diện Dark Mode hiện đại, responsive
│   └── samples/         # Thư mục chứa các ảnh mẫu thử nghiệm
│       ├── sample_geometric.png
│       ├── sample_document.png
│       └── sample_objects.png
│
└── templates/
    └── index.html       # Giao diện HTML semantic của ứng dụng
```
