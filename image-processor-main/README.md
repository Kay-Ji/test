# 🖼️ DSP Image Studio - Trình Chỉnh Sửa & Xử Lý Ảnh Kỹ Thuật Số

## 🪙 Tách, Đếm và Phân loại Đồng xu (Xử lý ảnh cổ điển)

Chuyển sang tab **🪙 Đồng xu** (hoặc chọn nhanh một ảnh trong menu **🖼️ Ảnh mẫu**) để thực hiện trọn vẹn bài toán **Tách – Đếm – Phân loại – Tính tổng mệnh giá**:

1. **Ba luồng thuật toán Tách đồng xu (Classical DSP Pipelines)**:
   - **Hough đa tỉ lệ + Distance Transform + Watershed** *(Khuyên dùng)*: Cân bằng tương phản cục bộ `CLAHE`, phát hiện vành tròn đa tỉ lệ trên cả kênh độ sáng lẫn sắc độ màu (`Chroma`), tạo bản đồ khoảng cách Euclid (`cv2.distanceTransform`) và hạt giống lõi để tách rời các đồng xu chạm mép bằng `cv2.watershed` ngay cả dưới bóng đổ nặng.
   - **Khử nền ánh sáng + Ngưỡng Otsu + Distance Transform + Watershed**: Chuẩn hóa độ lệch nền, phân ngưỡng tự động Otsu, lấp lỗ hình thái học bên trong mặt xu, tìm cực đại cục bộ trên bản đồ khoảng cách và phân vùng Watershed.
   - **Lọc trung vị + Ngưỡng Otsu + Hình thái học**: Nhanh gọn cho ảnh các đồng xu đặt rời trên nền trơn.
   - **Đo đường kính dưới mức pixel (Sub-pixel Radial Gradient Rim Refinement)**: Trích xuất biên độ gradient hướng tâm trong hệ tọa độ cực và lọc theo phân vị góc để đo chính xác đường kính ngay cả khi cạnh xu tiếp xúc với xu khác.

2. **Phân tích Chất liệu Kim loại Kháng Bóng Đổ (CIELAB & HSV)**:
   - Kết hợp độ bão hòa/sắc độ bất biến bóng đổ (`HSV`) và không gian màu cảm nhận `CIELAB` trên vùng đĩa trong của xu để phân biệt: **Kim loại Bạc**, **Đồng vàng (Brass)**, **Đồng đỏ (Copper)**, **Lưỡng kim (Bi-metallic — so sánh lõi trong & vành ngoài)**, hoặc **Ảnh mức xám**.

3. **Hai chế độ Phân loại Linh hoạt (Hybrid Classification)**:
   - **Tự động phân cụm (Không cần biết trước mệnh giá)**: Phân nhóm 1D theo kích thước (K-Means 1D / Dung sai đường kính) kết hợp màu kim loại (`Xu nhỏ`, `Xu vừa`, `Xu lớn` × chất liệu).
   - **Quy đổi Mệnh giá & Tính Tổng tiền**: Tích hợp sẵn danh mục **Tiền xu Việt Nam (VNĐ: 200đ, 500đ, 1.000đ, 2.000đ, 5.000đ)**, **Hoa Kỳ (USD)**, **Châu Âu (EUR)** và **Bảng mệnh giá tùy chỉnh**. Hỗ trợ cả **Tự động khớp tỉ lệ tối ưu (`mm/px`)** lẫn **Hiệu chuẩn theo Đồng chuẩn / Thủ công**.

4. **Trực quan hóa & Xuất báo cáo**:
   - Xem trực tiếp 4 bước xử lý DSP trung gian (*CLAHE*, *Mặt nạ tiền cảnh*, *Heatmap Distance Transform & Hạt giống*, *Ảnh đánh nhãn màu phân loại*).
   - Tải trọn bộ gói **`.zip`** gồm ảnh kết quả, bản đồ Watershed, bảng thống kê **CSV (hỗ trợ tiếng Việt Excel)** và các thư mục ảnh PNG nền trong suốt đã chia sẵn theo từng loại đồng xu.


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
