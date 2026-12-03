import io
import os
import base64
import zipfile
from coin_segmentation import coin_markers, split_touching, segment_coins_pipeline
from coin_classifier import (
    CURRENCY_CATALOGS,
    classify_and_annotate_coins,
    build_coins_zip_archive,
)
import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile, Form, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

app = FastAPI(title="Image Processing & DSP Web App")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

MAX_DIM = 3000  # Giới hạn kích thước ảnh tối đa để đảm bảo hiệu năng


# ==============================================================================
# TIỆN ÍCH DÙNG CHUNG (COMMON UTILITIES)
# ==============================================================================
def decode_image(contents: bytes) -> np.ndarray:
    """Giải mã file bytes thành numpy ndarray ảnh BGR."""
    arr = np.frombuffer(contents, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(status_code=400, detail="Tệp tin không phải là ảnh hợp lệ hoặc bị lỗi")
    return img


def to_base64(img: np.ndarray, ext: str = ".png") -> str:
    """Mã hóa ảnh thành Base64 Data URL (hỗ trợ cả ảnh BGR và BGRA có alpha)."""
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        raise HTTPException(status_code=500, detail="Không thể mã hóa ảnh sang base64")
    mime = "image/png" if ext == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(buf.tobytes()).decode()


def maybe_downscale(img: np.ndarray, max_dim: int = MAX_DIM) -> np.ndarray:
    """Thu nhỏ ảnh nếu vượt quá max_dim để tránh tràn bộ nhớ và timeout."""
    h, w = img.shape[:2]
    if max(h, w) <= max_dim:
        return img
    scale = max_dim / max(h, w)
    return cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)


def compute_histogram(img: np.ndarray) -> dict:
    """Tính toán lược đồ mức xám và 3 kênh màu RGB (mỗi kênh 256 giá trị)."""
    if len(img.shape) == 2:
        gray = img
        b, g, r = gray, gray, gray
    else:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        b, g, r = cv2.split(img)

    hist_gray = cv2.calcHist([gray], [0], None, [256], [0, 256]).flatten()
    hist_r = cv2.calcHist([r], [0], None, [256], [0, 256]).flatten()
    hist_g = cv2.calcHist([g], [0], None, [256], [0, 256]).flatten()
    hist_b = cv2.calcHist([b], [0], None, [256], [0, 256]).flatten()

    return {
        "gray": [int(v) for v in hist_gray],
        "r": [int(v) for v in hist_r],
        "g": [int(v) for v in hist_g],
        "b": [int(v) for v in hist_b],
    }


# ==============================================================================
# THUẬT TOÁN XỬ LÝ ẢNH & DSP CỐT LÕI
# ==============================================================================
def auto_white_balance_gray_world(img: np.ndarray) -> np.ndarray:
    """Thuật toán Gray-World tự động cân bằng trắng."""
    b, g, r = cv2.split(img)
    b_avg, g_avg, r_avg = np.mean(b), np.mean(g), np.mean(r)
    k = (b_avg + g_avg + r_avg) / 3.0
    b = np.clip(b * (k / (b_avg + 1e-5)), 0, 255).astype(np.uint8)
    g = np.clip(g * (k / (g_avg + 1e-5)), 0, 255).astype(np.uint8)
    r = np.clip(r * (k / (r_avg + 1e-5)), 0, 255).astype(np.uint8)
    return cv2.merge([b, g, r])


def adjust_temperature_tint(img: np.ndarray, temp: float, tint: float) -> np.ndarray:
    """Điều chỉnh nhiệt độ màu (ấm/lạnh) và sắc độ (tint lục/đỏ tím)."""
    res = img.astype(np.float32)
    # temp > 0: ấm (tăng Đỏ, giảm Lam); temp < 0: lạnh (tăng Lam, giảm Đỏ)
    if abs(temp) > 0.01:
        res[..., 2] = np.clip(res[..., 2] + temp * 0.5, 0, 255)  # R
        res[..., 0] = np.clip(res[..., 0] - temp * 0.5, 0, 255)  # B
    # tint > 0: magenta (giảm Lục, tăng Đỏ và Lam); tint < 0: green (tăng Lục)
    if abs(tint) > 0.01:
        res[..., 1] = np.clip(res[..., 1] - tint * 0.5, 0, 255)  # G
        res[..., 0] = np.clip(res[..., 0] + tint * 0.25, 0, 255)  # B
        res[..., 2] = np.clip(res[..., 2] + tint * 0.25, 0, 255)  # R
    return np.clip(res, 0, 255).astype(np.uint8)


def adjust_gamma(img: np.ndarray, gamma: float) -> np.ndarray:
    """Biến đổi độ sáng phi tuyến Gamma Correction: s = c * r^gamma."""
    inv_gamma = 1.0 / max(gamma, 0.01)
    table = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
    return cv2.LUT(img, table)


def equalize_color_histogram(img: np.ndarray) -> np.ndarray:
    """Cân bằng lược đồ xám toàn cục trên không gian màu YCrCb (kênh Y)."""
    ycrcb = cv2.cvtColor(img, cv2.COLOR_BGR2YCrCb)
    y, cr, cb = cv2.split(ycrcb)
    y = cv2.equalizeHist(y)
    return cv2.cvtColor(cv2.merge([y, cr, cb]), cv2.COLOR_YCrCb2BGR)


def upscale_image(img: np.ndarray, scale: int) -> np.ndarray:
    """Phóng to ảnh chất lượng cao sử dụng nội suy Lanczos 8x8."""
    h, w = img.shape[:2]
    return cv2.resize(img, (w * scale, h * scale), interpolation=cv2.INTER_LANCZOS4)


def detect_skew_angle(img: np.ndarray) -> float:
    """Phát hiện góc nghiêng của tài liệu bằng biến đổi Hough Lines."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    lines = cv2.HoughLines(edges, 1, np.pi / 180, 150)
    if lines is None:
        return 0.0
    angles = []
    for line in lines[:100]:
        _, theta = line[0]
        a = np.degrees(theta) - 90
        if -45 <= a <= 45:
            angles.append(a)
    return float(np.median(angles)) if angles else 0.0


def rotate_image(img: np.ndarray, angle: float, expand: bool = True) -> np.ndarray:
    """Xoay ảnh theo góc bất kỳ, có tùy chọn tự động mở rộng khung chứa (expand)."""
    h, w = img.shape[:2]
    c = (w / 2, h / 2)
    M = cv2.getRotationMatrix2D(c, angle, 1.0)
    if expand:
        cos, sin = abs(M[0, 0]), abs(M[0, 1])
        nw = int(h * sin + w * cos)
        nh = int(h * cos + w * sin)
        M[0, 2] += nw / 2 - c[0]
        M[1, 2] += nh / 2 - c[1]
    else:
        nw, nh = w, h
    return cv2.warpAffine(img, M, (nw, nh), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def auto_crop(img: np.ndarray) -> np.ndarray:
    """Tự động cắt bỏ viền trắng/đen xung quanh nội dung chính."""
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    cnts, _ = cv2.findContours(th, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return img
    c = max(cnts, key=cv2.contourArea)
    x, y, w, h = cv2.boundingRect(c)
    if w < 10 or h < 10:
        return img
    return img[y:y + h, x:x + w]


# ==============================================================================
# BỘ LỌC MIỀN TẦN SỐ (2D FFT / IFFT FILTERS)
# ==============================================================================
def process_fft_filter(img: np.ndarray, filter_type: str, cutoff: float, order: int = 2) -> tuple[np.ndarray, np.ndarray]:
    """
    Xử lý lọc ảnh trong miền tần số bằng 2D FFT & IFFT.
    Trả về: (Ảnh kết quả đã lọc, Ảnh phổ biên độ Fourier 2D chuẩn hóa)
    """
    is_color = (len(img.shape) == 3)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if is_color else img

    rows, cols = gray.shape
    crow, ccol = rows // 2, cols // 2

    # Tạo lưới khoảng cách tần số Euclid từ tâm phổ (0, 0)
    u = np.arange(rows) - crow
    v = np.arange(cols) - ccol
    U, V = np.meshgrid(v, u)
    D = np.sqrt(U**2 + V**2)

    cutoff = max(float(cutoff), 1.0)

    # Xây dựng ma trận mặt nạ lọc H(u, v)
    if filter_type == "fft_ideal_low":
        mask = (D <= cutoff).astype(np.float32)
    elif filter_type == "fft_ideal_high":
        mask = (D > cutoff).astype(np.float32)
    elif filter_type == "fft_gaussian_low":
        mask = np.exp(-(D**2) / (2 * (cutoff**2) + 1e-6)).astype(np.float32)
    elif filter_type == "fft_gaussian_high":
        mask = (1.0 - np.exp(-(D**2) / (2 * (cutoff**2) + 1e-6))).astype(np.float32)
    elif filter_type == "fft_butterworth_low":
        mask = (1.0 / (1.0 + (D / cutoff)**(2 * order))).astype(np.float32)
    elif filter_type == "fft_butterworth_high":
        mask = (1.0 / (1.0 + (cutoff / (D + 1e-6))**(2 * order))).astype(np.float32)
    else:  # Chỉ xem phổ biên độ không lọc
        mask = np.ones((rows, cols), dtype=np.float32)

    # 1. Tính phổ biên độ 2D của ảnh xám
    f_gray = np.fft.fft2(gray)
    fshift_gray = np.fft.fftshift(f_gray)
    mag_spectrum = np.log1p(np.abs(fshift_gray))
    spectrum_img = cv2.normalize(mag_spectrum, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)

    # 2. Áp dụng bộ lọc và IFFT2
    if is_color:
        channels = cv2.split(img)
        filtered_channels = []
        for ch in channels:
            f = np.fft.fft2(ch)
            fshift = np.fft.fftshift(f)
            fshift_filtered = fshift * mask
            f_ishift = np.fft.ifftshift(fshift_filtered)
            img_back = np.fft.ifft2(f_ishift)
            filtered_channels.append(np.clip(np.abs(img_back), 0, 255).astype(np.uint8))
        res_img = cv2.merge(filtered_channels)
    else:
        fshift_filtered = fshift_gray * mask
        f_ishift = np.fft.ifftshift(fshift_filtered)
        img_back = np.fft.ifft2(f_ishift)
        res_img = np.clip(np.abs(img_back), 0, 255).astype(np.uint8)

    return res_img, spectrum_img


# ==============================================================================
# API ENDPOINTS
# ==============================================================================

@app.post("/api/info")
async def get_image_info(file: UploadFile = File(...)):
    """Trả về thông tin metadata và lược đồ màu của ảnh tải lên."""
    img = maybe_downscale(decode_image(await file.read()))
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    mean_val = float(np.mean(gray))
    std_val = float(np.std(gray))
    hist = compute_histogram(img)
    return {
        "width": w,
        "height": h,
        "channels": 3 if len(img.shape) == 3 else 1,
        "aspect_ratio": round(w / h, 3),
        "mean_brightness": round(mean_val, 1),
        "contrast_std": round(std_val, 1),
        "histogram": hist,
    }


@app.post("/api/enhance")
async def enhance_image(
    file: UploadFile = File(...),
    brightness: float = Form(0.0),       # -100 đến 100
    contrast: float = Form(1.0),         # 0.1 đến 3.0
    gamma: float = Form(1.0),            # 0.1 đến 3.0
    temperature: float = Form(0.0),      # -100 đến 100 (lạnh -> ấm)
    tint: float = Form(0.0),             # -100 đến 100 (lục -> tím)
    saturation: float = Form(1.0),       # 0.0 đến 2.5
    hue: float = Form(0.0),              # -180 đến 180
    denoise: float = Form(0.0),          # 0 đến 30
    sharpen: float = Form(0.0),          # 0 đến 3.0
    clahe: float = Form(0.0),            # 0 đến 5.0
    hist_eq: int = Form(0),              # 0 hoặc 1 (Cân bằng Histogram toàn cục)
    auto_wb: int = Form(0),              # 0 hoặc 1 (Cân bằng trắng tự động Gray-World)
    hdr: int = Form(0),                  # 0 hoặc 1
    upscale: int = Form(1),              # 1, 2, 3, 4
):
    """Điểm cuối tăng cường chất lượng và căn chỉnh màu sắc toàn diện."""
    img = maybe_downscale(decode_image(await file.read()))
    result = img.copy()

    # 1. Cân bằng trắng tự động (Gray-World)
    if auto_wb:
        result = auto_white_balance_gray_world(result)

    # 2. Nhiệt độ màu & Sắc thái (Temperature / Tint)
    if abs(temperature) > 0.01 or abs(tint) > 0.01:
        result = adjust_temperature_tint(result, temperature, tint)

    # 3. Lọc nhiễu màu (Non-Local Means Denoising)
    if denoise > 0:
        h_val = int(denoise)
        result = cv2.fastNlMeansDenoisingColored(result, None, h_val, h_val, 7, 21)

    # 4. Độ tương phản & Độ sáng cơ bản
    if abs(contrast - 1.0) > 0.01 or abs(brightness) > 0.01:
        result = cv2.convertScaleAbs(result, alpha=contrast, beta=brightness)

    # 5. Gamma Correction
    if abs(gamma - 1.0) > 0.01:
        result = adjust_gamma(result, gamma)

    # 6. Cân bằng lược đồ xám toàn cục (Histogram Equalization)
    if hist_eq:
        result = equalize_color_histogram(result)

    # 7. Tăng tương phản thích nghi cục bộ (CLAHE trên kênh L)
    if clahe > 0:
        lab = cv2.cvtColor(result, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        clahe_obj = cv2.createCLAHE(clipLimit=float(clahe), tileGridSize=(8, 8))
        l = clahe_obj.apply(l)
        result = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)

    # 8. Độ bão hòa & Sắc độ (HSV Saturation & Hue)
    if abs(saturation - 1.0) > 0.01 or abs(hue) > 0.01:
        hsv = cv2.cvtColor(result, cv2.COLOR_BGR2HSV).astype(np.float32)
        if abs(saturation - 1.0) > 0.01:
            hsv[..., 1] = np.clip(hsv[..., 1] * saturation, 0, 255)
        if abs(hue) > 0.01:
            hsv[..., 0] = (hsv[..., 0] + (hue / 2.0)) % 180
        result = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

    # 9. Làm sắc nét (Unsharp Masking)
    if sharpen > 0:
        blurred = cv2.GaussianBlur(result, (0, 0), 3)
        result = cv2.addWeighted(result, 1.0 + sharpen, blurred, -sharpen, 0)

    # 10. HDR Detail Enhancement
    if hdr:
        result = cv2.detailEnhance(result, sigma_s=10, sigma_r=0.15)

    # 11. Phóng to ảnh (Upscaling)
    if upscale > 1:
        result = upscale_image(result, int(upscale))

    hist = compute_histogram(result)
    h, w = result.shape[:2]
    return {
        "image": to_base64(result),
        "width": w,
        "height": h,
        "histogram": hist,
    }


@app.post("/api/filter")
async def apply_filter(
    file: UploadFile = File(...),
    filter_type: str = Form(...),
    ksize: int = Form(5),                # Kích thước cửa sổ lọc
    sigma: float = Form(1.5),            # Sigma cho Gaussian
    canny_th1: int = Form(50),           # Ngưỡng thấp Canny
    canny_th2: int = Form(150),          # Ngưỡng cao Canny
    binary_th: int = Form(127),          # Ngưỡng nhị phân
    cutoff: float = Form(40.0),          # Tần số cắt D0 cho FFT
    order: int = Form(2),                # Bậc Butterworth
):
    """Điểm cuối áp dụng các bộ lọc trong miền không gian và miền tần số."""
    img = maybe_downscale(decode_image(await file.read()))
    spectrum_base64 = None

    # Đảm bảo ksize lẻ và tối thiểu là 3
    k = ksize if ksize % 2 == 1 else ksize + 1
    k = max(3, k)

    # --- NHÓM BỘ LỌC MIỀN TẦN SỐ (2D FFT) ---
    if filter_type.startswith("fft_"):
        result, spectrum = process_fft_filter(img, filter_type, cutoff, order)
        spectrum_base64 = to_base64(spectrum)

    # --- NHÓM BỘ LỌC LÀM MỊN (SMOOTHING) ---
    elif filter_type == "gaussian":
        result = cv2.GaussianBlur(img, (k, k), sigma)
    elif filter_type == "median":
        result = cv2.medianBlur(img, k)
    elif filter_type == "box":
        result = cv2.blur(img, (k, k))
    elif filter_type == "bilateral":
        result = cv2.bilateralFilter(img, d=k, sigmaColor=75, sigmaSpace=75)

    # --- NHÓM BỘ LỌC TÁCH BIÊN CẠNH (EDGE DETECTION) ---
    elif filter_type == "canny":
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, canny_th1, canny_th2)
        result = cv2.cvtColor(edges, cv2.COLOR_GRAY2BGR)
    elif filter_type in ("sobel_mag", "sobel_x", "sobel_y"):
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        sobelx = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        sobely = cv2.Sobel(gray, cv2.CV_64F, 0, 1, ksize=3)
        if filter_type == "sobel_x":
            s_out = cv2.convertScaleAbs(sobelx)
        elif filter_type == "sobel_y":
            s_out = cv2.convertScaleAbs(sobely)
        else:
            mag = np.hypot(sobelx, sobely)
            s_out = cv2.normalize(mag, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
        result = cv2.cvtColor(s_out, cv2.COLOR_GRAY2BGR)
    elif filter_type == "laplacian":
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        lap = cv2.Laplacian(gray, cv2.CV_64F, ksize=k)
        lap_out = cv2.convertScaleAbs(lap)
        result = cv2.cvtColor(lap_out, cv2.COLOR_GRAY2BGR)

    # --- NHÓM HIỆU ỨNG NGHỆ THUẬT & PHONG CÁCH ---
    elif filter_type == "emboss":
        kernel = np.array([[-2, -1, 0],
                           [-1,  1, 1],
                           [ 0,  1, 2]], dtype=np.float32)
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        emb = cv2.filter2D(gray, -1, kernel) + 128
        result = cv2.cvtColor(np.clip(emb, 0, 255).astype(np.uint8), cv2.COLOR_GRAY2BGR)
    elif filter_type == "pencil_sketch":
        gray, _ = cv2.pencilSketch(img, sigma_s=60, sigma_r=0.07, shade_factor=0.05)
        result = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    elif filter_type == "pencil_color":
        _, color_sketch = cv2.pencilSketch(img, sigma_s=60, sigma_r=0.07, shade_factor=0.05)
        result = color_sketch
    elif filter_type == "cartoon":
        result = cv2.stylization(img, sigma_s=60, sigma_r=0.45)
    elif filter_type == "sepia":
        kernel = np.array([[0.272, 0.534, 0.131],
                           [0.349, 0.686, 0.168],
                           [0.393, 0.769, 0.189]])
        result = cv2.transform(img, kernel)
        result = np.clip(result, 0, 255).astype(np.uint8)
    elif filter_type == "grayscale":
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        result = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    elif filter_type == "negative":
        result = cv2.bitwise_not(img)
    elif filter_type == "binary_threshold":
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        _, th = cv2.threshold(gray, binary_th, 255, cv2.THRESH_BINARY)
        result = cv2.cvtColor(th, cv2.COLOR_GRAY2BGR)
    else:
        result = img

    hist = compute_histogram(result)
    h, w = result.shape[:2]
    return {
        "image": to_base64(result),
        "spectrum": spectrum_base64,
        "width": w,
        "height": h,
        "histogram": hist,
    }


@app.post("/api/transform")
async def transform_image(
    file: UploadFile = File(...),
    auto_rotate: int = Form(0),
    rotate_slider: float = Form(0.0),
    rotate_90: int = Form(0),
    flip_h: int = Form(0),
    flip_v: int = Form(0),
    auto_crop_flag: int = Form(0, alias="auto_crop"),
    crop_x: int = Form(0),
    crop_y: int = Form(0),
    crop_w: int = Form(0),
    crop_h: int = Form(0),
    resize_w: int = Form(0),
    resize_h: int = Form(0),
    scale_pct: float = Form(100.0),
    translate_x: int = Form(0),
    translate_y: int = Form(0),
    shear_x: float = Form(0.0),
    shear_y: float = Form(0.0),
):
    """Điểm cuối xử lý hình học: xoay, lật, cắt xén, dịch chuyển, kéo xiên, co giãn."""
    img = maybe_downscale(decode_image(await file.read()))
    result = img.copy()
    detected_angle = 0.0

    # 1. Tự động phát hiện và sửa độ nghiêng
    if auto_rotate:
        detected_angle = detect_skew_angle(result)
        if abs(detected_angle) > 0.5:
            result = rotate_image(result, detected_angle, expand=True)

    # 2. Xoay góc tự do
    if abs(rotate_slider) > 0.01:
        result = rotate_image(result, rotate_slider, expand=True)

    # 3. Xoay nhanh 90° / 180° / 270°
    if rotate_90 == 1:
        result = cv2.rotate(result, cv2.ROTATE_90_CLOCKWISE)
    elif rotate_90 == 2:
        result = cv2.rotate(result, cv2.ROTATE_180)
    elif rotate_90 == 3:
        result = cv2.rotate(result, cv2.ROTATE_90_COUNTERCLOCKWISE)

    # 4. Lật đối xứng
    if flip_h and flip_v:
        result = cv2.flip(result, -1)
    elif flip_h:
        result = cv2.flip(result, 1)
    elif flip_v:
        result = cv2.flip(result, 0)

    # 5. Dịch chuyển (Translation)
    if translate_x or translate_y:
        h, w = result.shape[:2]
        M = np.float32([[1, 0, translate_x], [0, 1, translate_y]])
        result = cv2.warpAffine(result, M, (w, h), borderMode=cv2.BORDER_REPLICATE)

    # 6. Biến dạng xiên (Shear)
    if abs(shear_x) > 0.001 or abs(shear_y) > 0.001:
        h, w = result.shape[:2]
        M = np.float32([[1, shear_x, 0], [shear_y, 1, 0]])
        # Tính kích thước mới sau khi kéo xiên
        nw = int(w + abs(shear_x) * h)
        nh = int(h + abs(shear_y) * w)
        if shear_x < 0:
            M[0, 2] = abs(shear_x) * h
        if shear_y < 0:
            M[1, 2] = abs(shear_y) * w
        result = cv2.warpAffine(result, M, (nw, nh), borderMode=cv2.BORDER_REPLICATE)

    # 7. Cắt xén (Crop)
    if auto_crop_flag:
        result = auto_crop(result)
    elif crop_w > 0 and crop_h > 0:
        h, w = result.shape[:2]
        x1 = max(0, min(crop_x, w - 1))
        y1 = max(0, min(crop_y, h - 1))
        x2 = max(x1 + 1, min(crop_x + crop_w, w))
        y2 = max(y1 + 1, min(crop_y + crop_h, h))
        result = result[y1:y2, x1:x2]

    # 8. Thay đổi kích thước (Resize / Scale)
    if resize_w > 0 and resize_h > 0:
        result = cv2.resize(result, (resize_w, resize_h), interpolation=cv2.INTER_AREA if (resize_w < result.shape[1]) else cv2.INTER_CUBIC)
    elif abs(scale_pct - 100.0) > 0.1:
        s = scale_pct / 100.0
        h, w = result.shape[:2]
        result = cv2.resize(result, (max(1, int(w * s)), max(1, int(h * s))), interpolation=cv2.INTER_AREA if s < 1.0 else cv2.INTER_CUBIC)

    hist = compute_histogram(result)
    h, w = result.shape[:2]
    return {
        "image": to_base64(result),
        "detected_angle": round(detected_angle, 2),
        "width": w,
        "height": h,
        "histogram": hist,
    }


@app.post("/api/segment")
async def segment_image(
    file: UploadFile = File(...),
    mode: str = Form("adaptive_gaussian"),  # adaptive_gaussian, adaptive_mean, otsu, color_range
    block_size: int = Form(31),
    C: float = Form(5.0),
    invert: int = Form(1),
    morph_op: str = Form("open"),           # none, open, close, dilate, erode
    morph_ksize: int = Form(3),
    min_area: int = Form(100),
    max_area: int = Form(0),                # 0 = không giới hạn
    remove_bg: int = Form(0),               # Tách nền thành ảnh trong suốt (transparent PNG)
    h_min: int = Form(0),
    h_max: int = Form(180),
    s_min: int = Form(50),
    s_max: int = Form(255),
    v_min: int = Form(50),
    v_max: int = Form(255),
):
    """Điểm cuối phân đoạn đối tượng, tách ngưỡng nhị phân và bóc tách vật thể nền trong suốt."""
    source = decode_image(await file.read())
    img = maybe_downscale(source)
    source_scale = source.shape[1] / img.shape[1]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)

    # 1. Tính toán mặt nạ nhị phân theo từng chế độ
    if mode == "color_range":
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        lower = np.array([h_min, s_min, v_min], dtype=np.uint8)
        upper = np.array([h_max, s_max, v_max], dtype=np.uint8)
        binary = cv2.inRange(hsv, lower, upper)
        if invert:
            binary = cv2.bitwise_not(binary)
    elif mode == "coins_touching":
        binary, cores, circles = coin_markers(gray)
    elif mode == "coins":
        smooth = cv2.medianBlur(gray, 5)
        _, binary = cv2.threshold(smooth, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        border = np.concatenate((binary[0], binary[-1], binary[:, 0], binary[:, -1]))
        if np.median(border) > 0:
            binary = cv2.bitwise_not(binary)
    elif mode == "otsu":
        thresh_type = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
        _, binary = cv2.threshold(gray, 0, 255, thresh_type + cv2.THRESH_OTSU)
    else:  # adaptive_gaussian hoặc adaptive_mean
        bs = block_size if block_size % 2 == 1 else block_size + 1
        bs = max(3, bs)
        adapt_method = cv2.ADAPTIVE_THRESH_GAUSSIAN_C if mode == "adaptive_gaussian" else cv2.ADAPTIVE_THRESH_MEAN_C
        thresh_type = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
        binary = cv2.adaptiveThreshold(gray, 255, adapt_method, thresh_type, bs, int(C))

    # 2. Xử lý hình thái học Morphology
    if morph_op != "none":
        k_size = morph_ksize if morph_ksize % 2 == 1 else morph_ksize + 1
        kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_size, k_size))
        if morph_op == "open":
            binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel, iterations=1)
        elif morph_op == "close":
            binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel, iterations=1)
        elif morph_op == "dilate":
            binary = cv2.dilate(binary, kernel, iterations=1)
        elif morph_op == "erode":
            binary = cv2.erode(binary, kernel, iterations=1)

    if mode == "coins_touching":
        foreground = binary
        binary, cores = split_touching(binary, cores)

    # 3. Tạo ảnh xóa phông (Transparent Background PNG)
    b, g, r = cv2.split(img)
    bgra_full = cv2.merge([b, g, r, binary])
    transparent_full_b64 = to_base64(bgra_full)

    # 4. Tìm đường viền các đối tượng (Contour Detection)
    cnts, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    annotated = img.copy()
    objects = []

    for c in cnts:
        area = float(cv2.contourArea(c))
        if area < min_area:
            continue
        if max_area > 0 and area > max_area:
            continue

        perimeter = float(cv2.arcLength(c, True))
        x, y, w, h = cv2.boundingRect(c)

        if mode in ("coins", "coins_touching"):
            circularity = 4 * np.pi * area / max(perimeter ** 2, 1)
            if circularity < 0.78 or min(w, h) / max(w, h) < 0.83:
                continue

        # Tạo mặt nạ trong suốt cho riêng đối tượng này
        mask = np.zeros(gray.shape, np.uint8)
        cv2.drawContours(mask, [c], -1, 255, -1)
        obj_bgra = cv2.merge([b, g, r, mask])
        cropped = obj_bgra[y:y + h, x:x + w]

        obj_id = len(objects) + 1
        measurement = {}
        if mode == "coins_touching":
            inside = [r for cx, cy, r in circles
                      if cv2.pointPolygonTest(c, (float(cx), float(cy)), False) >= 0]
            if len(inside) == 1:
                measurement["diameter_px"] = round(float(2 * inside[0] * source_scale), 2)
        objects.append({
            **measurement,
            "id": obj_id,
            "area": round(area, 1),
            "perimeter": round(perimeter, 1),
            "bbox": [int(x), int(y), int(w), int(h)],
            "aspect_ratio": round(w / max(1, h), 2),
            "image": to_base64(cropped),
        })

        # Vẽ bounding box màu xanh neon và nhãn số thứ tự
        cv2.rectangle(annotated, (x, y), (x + w, y + h), (0, 255, 100), 2)
        cv2.putText(annotated, f"#{obj_id}", (x, max(y - 6, 18)),
                    cv2.FONT_HERSHEY_DUPLEX, 0.6, (0, 255, 100), 2)

    return {
        **({"original": to_base64(img), "foreground": to_base64(foreground),
            "cores": to_base64(cores)} if mode == "coins_touching" else {}),
        "binary": to_base64(binary),
        "annotated": to_base64(annotated),
        "transparent": transparent_full_b64,
        "objects": objects,
        "count": len(objects),
    }


# ==============================================================================
# BÀI TOÁN TÁCH, ĐẾM VÀ PHÂN LOẠI ĐỒNG XU (COIN SEGMENTATION & CLASSIFICATION)
# ==============================================================================
@app.get("/api/coins/catalogs")
async def get_coin_catalogs():
    """Trả về danh sách bộ tiền xu chuẩn (VNĐ, USD, EUR) để hiển thị và tùy biến."""
    return CURRENCY_CATALOGS


@app.post("/api/coins/analyze")
async def analyze_coins(
    file: UploadFile = File(...),
    seg_method: str = Form("hough_watershed"),    # hough_watershed, dist_watershed, otsu_simple
    classify_mode: str = Form("auto_combined"),   # auto_combined, denomination, auto_size, auto_material
    currency_preset: str = Form("VND"),           # VND, USD, EUR, CUSTOM
    custom_catalog: str = Form(""),               # JSON danh mục tùy chỉnh
    scale_mode: str = Form("auto"),               # auto, reference, manual
    ref_coin_id: int = Form(0),
    ref_diameter_mm: float = Form(0.0),
    manual_mm_per_px: float = Form(0.0),
    size_tolerance: float = Form(0.10),           # Dung sai kích thước (0.04 -> 0.30)
    num_clusters: int = Form(0),                  # 0 = tự động, >0 = K-Means 1D
    morph_ksize: int = Form(3),
    min_area: int = Form(100),
    min_circularity: float = Form(0.78),
    peak_ratio: float = Form(0.45),
    remove_bg: int = Form(0),
):
    """Tách đồng xu rời/chạm mép, đo kích thước dưới pixel, phân tích kim loại và phân loại."""
    source = decode_image(await file.read())
    img = maybe_downscale(source)
    source_scale = source.shape[1] / img.shape[1]

    seg = segment_coins_pipeline(
        img,
        method=seg_method,
        morph_ksize=morph_ksize,
        min_area=min_area,
        min_circularity=min_circularity,
        peak_ratio=peak_ratio,
    )

    cls_res = classify_and_annotate_coins(
        img,
        seg,
        source_scale=source_scale,
        classify_mode=classify_mode,
        currency_preset=currency_preset,
        custom_catalog_json=custom_catalog,
        scale_mode=scale_mode,
        ref_coin_id=ref_coin_id,
        ref_diameter_mm=ref_diameter_mm,
        manual_mm_per_px=manual_mm_per_px,
        size_tolerance=size_tolerance,
        num_clusters=num_clusters,
    )

    # Tạo ảnh xóa phông PNG toàn cục từ các vùng đồng xu hợp lệ
    clean_mask = np.zeros(img.shape[:2], dtype=np.uint8)
    for cand in seg["candidates"]:
        cv2.drawContours(clean_mask, [cand["contour"]], -1, 255, -1)
    b_ch, g_ch, r_ch = cv2.split(img)
    transparent_b64 = to_base64(cv2.merge([b_ch, g_ch, r_ch, clean_mask]))

    annotated_img = cls_res["annotated"]
    public_coins = [
        {k: v for k, v in coin.items() if not k.startswith("_")}
        for coin in cls_res["coins"]
    ]

    return {
        "count": cls_res["summary"]["total_coins"],
        "summary": cls_res["summary"],
        "classes": cls_res["classes"],
        "coins": public_coins,
        "steps": {
            "preprocessed": to_base64(seg["preprocessed"]),
            "foreground": to_base64(seg["foreground"]),
            "distance_map": to_base64(seg["distance_heatmap"]),
            "separated_mask": to_base64(seg["separated"]),
            "annotated": to_base64(annotated_img),
            "transparent": transparent_b64,
        },
        "histogram": compute_histogram(annotated_img),
    }


@app.post("/api/coins/export-zip")
async def export_coins_zip(
    file: UploadFile = File(...),
    seg_method: str = Form("hough_watershed"),
    classify_mode: str = Form("auto_combined"),
    currency_preset: str = Form("VND"),
    custom_catalog: str = Form(""),
    scale_mode: str = Form("auto"),
    ref_coin_id: int = Form(0),
    ref_diameter_mm: float = Form(0.0),
    manual_mm_per_px: float = Form(0.0),
    size_tolerance: float = Form(0.10),
    num_clusters: int = Form(0),
    morph_ksize: int = Form(3),
    min_area: int = Form(100),
    min_circularity: float = Form(0.78),
    peak_ratio: float = Form(0.45),
):
    """Xuất tệp ZIP chứa ảnh phân loại, bản đồ Watershed, báo cáo CSV và thư mục PNG từng loại xu."""
    source = decode_image(await file.read())
    img = maybe_downscale(source)
    source_scale = source.shape[1] / img.shape[1]

    seg = segment_coins_pipeline(
        img,
        method=seg_method,
        morph_ksize=morph_ksize,
        min_area=min_area,
        min_circularity=min_circularity,
        peak_ratio=peak_ratio,
    )
    cls_res = classify_and_annotate_coins(
        img,
        seg,
        source_scale=source_scale,
        classify_mode=classify_mode,
        currency_preset=currency_preset,
        custom_catalog_json=custom_catalog,
        scale_mode=scale_mode,
        ref_coin_id=ref_coin_id,
        ref_diameter_mm=ref_diameter_mm,
        manual_mm_per_px=manual_mm_per_px,
        size_tolerance=size_tolerance,
        num_clusters=num_clusters,
    )

    zip_bytes = build_coins_zip_archive(
        annotated_bgr=cls_res["annotated"],
        separated_mask=seg["separated"],
        distance_heatmap=seg["distance_heatmap"],
        coins=cls_res["coins"],
        classes=cls_res["classes"],
        summary=cls_res["summary"],
    )
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="ket_qua_phan_loai_dong_xu.zip"'},
    )


# ==============================================================================
# SERVE TRANG CHỦ & MAIN ENTRYPOINT
# ==============================================================================
@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(TEMPLATES_DIR, "index.html"))


if __name__ == "__main__":
    import uvicorn
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "8000"))
    print("\n" + "=" * 60)
    print(f"🚀 Ứng dụng Chỉnh sửa Ảnh & DSP đang chạy tại: http://{host}:{port}")
    print("=" * 60 + "\n")
    uvicorn.run(app, host=host, port=port)
