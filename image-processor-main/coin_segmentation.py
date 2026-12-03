"""
Thuật toán Tách Đồng Xu bằng Xử Lý Ảnh Cổ Điển (Classical DSP / OpenCV).

Hỗ trợ 3 luồng phân đoạn:
1. `hough_watershed`: CLAHE + Vành tròn Hough đa tỉ lệ (Luminance & Chroma) +
   Biến đổi khoảng cách (Distance Transform) + Watershed tách xu chạm mép.
2. `dist_watershed`: Khử nền/chuẩn hóa sáng + Otsu + Lấp lỗ hình thái học +
   Euclidean Distance Transform + Cực đại cục bộ (Regional Maxima) + Watershed.
3. `otsu_simple`: Lọc trung vị + Ngưỡng tự động Otsu + Nhận diện nền viền ảnh
   (phù hợp cho ảnh xu đặt rời trên nền trơn).

Đồng thời tinh chỉnh bán kính vành xu ở mức dưới pixel (Sub-pixel Radial Gradient
Rim Refinement) để đo đường kính chính xác ngay cả khi các xu chạm nhau.
"""
from __future__ import annotations

import cv2
import numpy as np


# ==============================================================================
# CÁC HÀM CỐT LÕI (GIỮ TƯƠNG THÍCH NGƯỢC VỚI /api/segment)
# ==============================================================================
def coin_markers(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray, list[tuple[float, float, float]]]:
    """Phát hiện vành tròn dưới ánh sáng không đều và tạo hạt giống tách xu."""
    # Giới hạn kích thước bộ tích lũy Hough trên ảnh lớn.
    scale = min(1.0, 1100 / max(gray.shape))
    small = cv2.resize(gray, None, fx=scale, fy=scale) if scale < 1 else gray
    smooth = cv2.GaussianBlur(small, (5, 5), 1.4)
    contrast = cv2.createCLAHE(2, (8, 8)).apply(smooth)
    foreground = np.zeros_like(gray)
    cores = np.zeros_like(gray)
    if min(small.shape) < 12:
        return foreground, cores, []
    circles = cv2.HoughCircles(
        contrast, cv2.HOUGH_GRADIENT_ALT, 1.25, 10, param1=150, param2=0.65,
        minRadius=5, maxRadius=max(6, min(small.shape) // 3),
    )
    if circles is not None and len(circles[0]) >= 5:
        radii = circles[0, :, 2]
        typical = np.median(radii)
        if np.median(np.abs(radii - typical)) < typical * 0.2:
            # Các đồng xu cỡ gần nhau: nén họa tiết dập nổi và cung nối nhiều xu.
            min_r = max(4, int(0.65 * typical))
            min_dist = max(8.0, min(float(typical * 1.5), float(min_r * 1.85)))
            refined = cv2.HoughCircles(
                contrast, cv2.HOUGH_GRADIENT, 1, min_dist,
                param1=85, param2=25, minRadius=min_r,
                maxRadius=int(1.45 * typical),
            )
            if refined is not None:
                # Giữ lại các vành nhỏ hơn nằm ngoài các đĩa đã tinh chỉnh.
                extra = [
                    c for c in circles[0]
                    if c[2] < 0.65 * typical
                    and all(np.hypot(c[0] - u, c[1] - v) > r for u, v, r in refined[0])
                ]
                circles = np.array([[*refined[0], *extra]])
    accepted: list[tuple[float, float, float]] = []
    raw_list = [] if circles is None else list(circles[0] / scale)
    for x, y, radius in raw_list:
        replaced = False
        skip = False
        for idx_a, (u, v, r) in enumerate(accepted):
            dist_c = np.hypot(x - u, y - v)
            if dist_c < 0.75 * min(radius, r):
                # Nếu 2 vành đồng tâm thực sự (xu lưỡng kim có lõi trong và vành ngoài), ưu tiên vành ngoài
                if dist_c < 0.22 * min(radius, r) and r < radius <= 1.90 * r:
                    accepted[idx_a] = (float(x), float(y), float(radius))
                    replaced = True
                else:
                    skip = True
                break
        if not skip and not replaced:
            accepted.append((float(x), float(y), float(radius)))
    for x, y, radius in accepted:
        center = (round(float(x)), round(float(y)))
        cv2.circle(foreground, center, round(float(radius)), 255, -1)
        cv2.circle(cores, center, max(1, round(float(radius) * 0.45)), 255, -1)
    return foreground, cores, accepted


def split_touching(binary: np.ndarray, cores: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Tách các vùng xu dính nhau bằng thuật toán Marker-Controlled Watershed."""
    cores = cv2.bitwise_and(cores, binary)
    _, markers = cv2.connectedComponents(cores)
    # Đệm viền 1px để vật thể chạm mép ảnh vẫn có ranh giới ngoài hợp lệ.
    padded = cv2.copyMakeBorder(binary, 1, 1, 1, 1, cv2.BORDER_CONSTANT)
    markers = np.pad(markers, 1)
    markers[padded == 0] = markers.max() + 1
    cv2.watershed(cv2.cvtColor(padded, cv2.COLOR_GRAY2BGR), markers)
    separated = binary.copy()
    boundaries = (markers[1:-1, 1:-1] <= 0).astype(np.uint8)
    separated[cv2.dilate(boundaries, np.ones((3, 3), np.uint8)) > 0] = 0
    return separated, cores


# ==============================================================================
# TINH CHỈNH BÁN KÍNH DƯỚI PIXEL & BẢN ĐỒ KHOẢNG CÁCH (DSP NÂNG CAO)
# ==============================================================================
def precompute_lab_gradients(img_bgr: np.ndarray) -> tuple[np.ndarray, ...]:
    """Tính trước đạo hàm Sobel trên 3 kênh CIELAB để đo vành xu nhanh và chính xác."""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    gx_l = cv2.Sobel(lab[:, :, 0], cv2.CV_32F, 1, 0, ksize=3)
    gy_l = cv2.Sobel(lab[:, :, 0], cv2.CV_32F, 0, 1, ksize=3)
    gx_a = cv2.Sobel(lab[:, :, 1], cv2.CV_32F, 1, 0, ksize=3)
    gy_a = cv2.Sobel(lab[:, :, 1], cv2.CV_32F, 0, 1, ksize=3)
    gx_b = cv2.Sobel(lab[:, :, 2], cv2.CV_32F, 1, 0, ksize=3)
    gy_b = cv2.Sobel(lab[:, :, 2], cv2.CV_32F, 0, 1, ksize=3)
    return gx_l, gy_l, gx_a, gy_a, gx_b, gy_b


def refine_circle_rim(
    grads: tuple[np.ndarray, ...],
    cx: float,
    cy: float,
    r_init: float,
) -> float:
    """
    Tinh chỉnh bán kính đồng xu dưới mức pixel dựa trên biên độ gradient hướng tâm
    trong hệ tọa độ cực (Polar Radial Gradient Profile).
    Sử dụng phân vị thứ 65 theo góc để miễn nhiễm với đoạn cung bị chạm vào xu bên cạnh.
    """
    if r_init < 4.0:
        return float(r_init)
    gx_l, gy_l, gx_a, gy_a, gx_b, gy_b = grads

    r_min = max(3.0, r_init * 0.87)
    r_max = r_init * 1.13
    radii = np.linspace(r_min, r_max, 53, dtype=np.float32)
    angles = np.linspace(0.0, 2.0 * np.pi, 72, endpoint=False, dtype=np.float32)
    cos_t = np.cos(angles)[:, None]
    sin_t = np.sin(angles)[:, None]

    xs = cx + cos_t * radii[None, :]
    ys = cy + sin_t * radii[None, :]

    gxl = cv2.remap(gx_l, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gyl = cv2.remap(gy_l, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gxa = cv2.remap(gx_a, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gya = cv2.remap(gy_a, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gxb = cv2.remap(gx_b, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    gyb = cv2.remap(gy_b, xs, ys, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)

    rad_l = np.abs(gxl * cos_t + gyl * sin_t)
    rad_c = np.hypot(gxa * cos_t + gya * sin_t, gxb * cos_t + gyb * sin_t)
    rad_grad = rad_l + 1.5 * rad_c

    profile = np.percentile(rad_grad, 65, axis=0)
    prior = np.exp(-0.5 * ((radii - r_init) / (0.085 * r_init)) ** 2)
    score = profile * prior

    idx = int(np.argmax(score))
    if 0 < idx < len(radii) - 1:
        y0, y1, y2 = float(score[idx - 1]), float(score[idx]), float(score[idx + 1])
        denom = y0 - 2.0 * y1 + y2
        delta = 0.5 * (y0 - y2) / denom if abs(denom) > 1e-6 else 0.0
        step = float(radii[1] - radii[0])
        return float(radii[idx] + np.clip(delta, -0.5, 0.5) * step)
    return float(radii[idx])


def estimate_contour_circle(contour: np.ndarray, binary_sep: np.ndarray) -> tuple[float, float, float]:
    """
    Ước lượng tâm và bán kính thực từ đường bao đối tượng.
    Loại trừ các điểm biên nằm sát đường cắt thẳng của Watershed để không bị hụt bán kính.
    """
    M = cv2.moments(contour)
    if M["m00"] > 1e-3:
        cx = float(M["m10"] / M["m00"])
        cy = float(M["m01"] / M["m00"])
    else:
        (cx, cy), r_enc = cv2.minEnclosingCircle(contour)
        return float(cx), float(cy), float(r_enc)

    pts = contour.reshape(-1, 2).astype(np.float32)
    dists = np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)
    if len(dists) >= 8:
        # Phân vị 75% giữ lại đúng cung tròn tự nhiên bên ngoài, bỏ qua dây cung cắt Watershed.
        r_est = float(np.percentile(dists, 75))
    else:
        r_est = float(np.sqrt(cv2.contourArea(contour) / np.pi))
    return cx, cy, r_est


def render_distance_heatmap(binary: np.ndarray, cores: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """
    Tính biến đổi khoảng cách Euclid (Distance Transform) và tạo ảnh Heatmap trực quan
    kèm viền trắng đánh dấu các hạt giống lõi (Markers) cho Watershed.
    """
    dist = cv2.distanceTransform(binary, cv2.DIST_L2, 5)
    if np.max(dist) > 0:
        dist_norm = cv2.normalize(dist, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    else:
        dist_norm = np.zeros_like(binary)
    heatmap = cv2.applyColorMap(dist_norm, cv2.COLORMAP_TURBO)
    heatmap[binary == 0] = (18, 20, 26)  # Nền tối đồng bộ giao diện

    if cores is not None and np.any(cores > 0):
        core_cnts, _ = cv2.findContours(cores, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(heatmap, core_cnts, -1, (255, 255, 255), 1, cv2.LINE_AA)
    return dist, heatmap


def _detect_chroma_circles(img_bgr: np.ndarray, existing: list[tuple[float, float, float]]) -> list[tuple[float, float, float]]:
    """Bổ sung phát hiện vành xu trên kênh sắc độ màu (Chroma) cho xu đồng màu độ sáng với nền."""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    a = lab[:, :, 1].astype(np.float32) - 128.0
    b = lab[:, :, 2].astype(np.float32) - 128.0
    chroma = np.hypot(a, b)
    if np.percentile(chroma, 95) < 10.0:
        return []

    chroma_u8 = cv2.normalize(chroma, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    scale = min(1.0, 1100 / max(chroma_u8.shape))
    small = cv2.resize(chroma_u8, None, fx=scale, fy=scale) if scale < 1 else chroma_u8
    if min(small.shape) < 12:
        return []
    smooth = cv2.GaussianBlur(small, (5, 5), 1.4)
    contrast = cv2.createCLAHE(2, (8, 8)).apply(smooth)
    circles = cv2.HoughCircles(
        contrast, cv2.HOUGH_GRADIENT_ALT, 1.25, 12, param1=140, param2=0.72,
        minRadius=6, maxRadius=max(7, min(small.shape) // 3),
    )
    if circles is None:
        return []
    added: list[tuple[float, float, float]] = []
    all_known = list(existing)
    for x, y, radius in circles[0] / scale:
        # Cho phép đi qua nếu đây là vành ngoài lớn hơn của xu lưỡng kim đồng tâm
        is_outer_upgrade = any(
            np.hypot(x - u, y - v) < 0.22 * min(radius, r) and r < radius <= 1.90 * r
            for u, v, r in all_known
        )
        if not is_outer_upgrade and any(np.hypot(x - u, y - v) < 0.80 * min(radius, r) for u, v, r in all_known):
            continue
        item = (float(x), float(y), float(radius))
        added.append(item)
        all_known.append(item)
    return added


def _foreground_by_illumination_otsu(img_bgr: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Tạo ảnh chuẩn hóa ánh sáng và mặt nạ tiền cảnh bằng độ lệch nền kết hợp Otsu
    và lấp lỗ hình thái học (phục vụ chế độ Distance Transform + Watershed).
    """
    h, w = img_bgr.shape[:2]
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
    L, A, B = lab[:, :, 0], lab[:, :, 1], lab[:, :, 2]

    bw = max(3, min(h, w) // 25)
    border = np.zeros((h, w), dtype=bool)
    border[:bw, :] = border[-bw:, :] = border[:, :bw] = border[:, -bw:] = True

    med_L = float(np.median(L[border]))
    med_A = float(np.median(A[border]))
    med_B = float(np.median(B[border]))
    border_iqr = float(np.percentile(L[border], 75) - np.percentile(L[border], 25))

    chroma_diff = np.hypot(A - med_A, B - med_B)
    if border_iqr < 24.0:
        # Nền tương đối đồng đều: tính khoảng cách màu + sáng trực tiếp so với viền nền.
        lum_diff = np.abs(L - med_L)
        score = np.hypot(lum_diff, 2.0 * chroma_diff)
    else:
        # Nền có bóng đổ nghiêng: ước lượng mặt phẳng/nền trơn bậc thấp bằng lưới thu nhỏ.
        small_L = cv2.resize(L, (32, 32), interpolation=cv2.INTER_AREA)
        smooth_bg = cv2.GaussianBlur(small_L, (15, 15), 5.0)
        bg_L = cv2.resize(smooth_bg, (w, h), interpolation=cv2.INTER_CUBIC)
        lum_diff = np.abs(L - bg_L)
        score = lum_diff + 2.2 * chroma_diff

    preprocessed = cv2.normalize(score, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    preprocessed = cv2.medianBlur(preprocessed, 5)
    _, binary = cv2.threshold(preprocessed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)

    # Đóng khe hở nhỏ trên vành và lấp các lỗ thủng dập nổi bên trong đồng xu.
    se_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, se_close)

    inv = cv2.bitwise_not(binary)
    num_l, labels, stats, _ = cv2.connectedComponentsWithStats(inv)
    max_hole_area = (min(h, w) * 0.14) ** 2
    for idx in range(1, num_l):
        x0, y0, ww, hh, area = stats[idx]
        touches_border = (x0 <= 0 or y0 <= 0 or x0 + ww >= w or y0 + hh >= h)
        if not touches_border and area < max_hole_area:
            binary[labels == idx] = 255

    return preprocessed, binary


def segment_coins_pipeline(
    img_bgr: np.ndarray,
    method: str = "hough_watershed",
    morph_ksize: int = 3,
    min_area: int = 100,
    min_circularity: float = 0.78,
    peak_ratio: float = 0.45,
) -> dict:
    """
    Thực thi toàn bộ luồng tách đồng xu cổ điển và trả về:
    - `candidates`: danh sách đồng xu đã tách kèm contour, tâm, đường kính dưới pixel.
    - `preprocessed`, `foreground`, `distance_heatmap`, `cores`, `separated`: ảnh các bước trung gian.
    """
    gray = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY)
    clahe_vis = cv2.createCLAHE(2.0, (8, 8)).apply(cv2.GaussianBlur(gray, (5, 5), 1.2))
    k_sz = max(3, morph_ksize if morph_ksize % 2 == 1 else morph_ksize + 1)
    se_morph = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_sz, k_sz))

    circles: list[tuple[float, float, float]] = []

    if method == "otsu_simple":
        preprocessed = cv2.medianBlur(gray, 5)
        _, foreground = cv2.threshold(preprocessed, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        border = np.concatenate((foreground[0], foreground[-1], foreground[:, 0], foreground[:, -1]))
        if np.median(border) > 0:
            foreground = cv2.bitwise_not(foreground)
        foreground = cv2.morphologyEx(foreground, cv2.MORPH_OPEN, se_morph)
        # Lấp lỗ nhỏ bên trong mặt xu
        inv = cv2.bitwise_not(foreground)
        num_l, labels, stats, _ = cv2.connectedComponentsWithStats(inv)
        max_hole = (min(gray.shape) * 0.12) ** 2
        for idx in range(1, num_l):
            x0, y0, ww, hh, area = stats[idx]
            if x0 > 0 and y0 > 0 and x0 + ww < gray.shape[1] and y0 + hh < gray.shape[0] and area < max_hole:
                foreground[labels == idx] = 255
        dist, dist_heatmap = render_distance_heatmap(foreground, None)
        cores = (dist > 0.45 * max(1.0, float(np.max(dist)))).astype(np.uint8) * 255
        separated = foreground.copy()

    elif method == "dist_watershed":
        preprocessed, foreground = _foreground_by_illumination_otsu(img_bgr)
        foreground = cv2.morphologyEx(foreground, cv2.MORPH_OPEN, se_morph)
        dist = cv2.distanceTransform(foreground, cv2.DIST_L2, 5)
        dist_smooth = cv2.GaussianBlur(dist, (5, 5), 1.3)

        pos_vals = dist[dist > 0]
        nms_diam = max(9, int(round(np.percentile(pos_vals, 75) * 0.85)) | 1) if len(pos_vals) > 0 else 11
        se_nms = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (nms_diam, nms_diam))
        dilated = cv2.dilate(dist_smooth, se_nms)
        min_r_peak = max(5.0, float(np.sqrt(max(min_area, 50) / np.pi)) * 0.75)
        local_max = (dist_smooth >= dilated - 1e-4) & (dist >= min_r_peak)

        num_p, _, _, centroids = cv2.connectedComponentsWithStats(local_max.astype(np.uint8))
        cores = np.zeros_like(foreground)
        ratio = float(np.clip(peak_ratio, 0.25, 0.80))
        for cx_p, cy_p in centroids[1:]:
            ix, iy = int(round(cx_p)), int(round(cy_p))
            r_peak = float(dist[iy, ix])
            if r_peak < min_r_peak:
                continue
            circles.append((float(cx_p), float(cy_p), r_peak))
            cv2.circle(cores, (ix, iy), max(2, int(round(r_peak * ratio))), 255, -1)

        if np.any(cores > 0):
            separated, cores = split_touching(foreground, cores)
        else:
            separated = foreground.copy()
        _, dist_heatmap = render_distance_heatmap(foreground, cores)

    else:  # Default: "hough_watershed"
        preprocessed = clahe_vis
        foreground, cores, circles = coin_markers(gray)
        # Bổ sung kênh sắc độ màu (Chroma) và nâng cấp vành ngoài nếu thực sự có vành màu lưỡng kim
        extra_chroma = _detect_chroma_circles(img_bgr, circles)
        if extra_chroma:
            lab_chk = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB).astype(np.float32)
            raw_chroma = np.hypot(lab_chk[:, :, 1] - 128.0, lab_chk[:, :, 2] - 128.0)
            yy_c, xx_c = np.ogrid[:gray.shape[0], :gray.shape[1]]
            changed = False
            for x, y, radius in extra_chroma:
                upgraded = False
                for idx_c, (u, v, r) in enumerate(circles):
                    if np.hypot(x - u, y - v) < 0.20 * min(radius, r) and 1.25 * r <= radius <= 1.90 * r:
                        annulus = (np.hypot(xx_c - x, yy_c - y) >= r * 1.05) & (np.hypot(xx_c - x, yy_c - y) <= radius * 0.92)
                        if np.count_nonzero(annulus) >= 20 and float(np.median(raw_chroma[annulus])) >= 14.0:
                            circles[idx_c] = (x, y, radius)
                            changed = True
                        upgraded = True
                        break
                if not upgraded:
                    disc = np.hypot(xx_c - x, yy_c - y) <= radius * 0.80
                    if np.count_nonzero(disc) >= 20 and float(np.median(raw_chroma[disc])) >= 14.0:
                        circles.append((x, y, radius))
                        changed = True
            if changed:
                foreground = np.zeros_like(gray)
                cores = np.zeros_like(gray)
                for x, y, radius in circles:
                    center = (round(x), round(y))
                    cv2.circle(foreground, center, round(radius), 255, -1)
                    cv2.circle(cores, center, max(1, round(radius * 0.45)), 255, -1)

        if morph_ksize > 0:
            se_rect = cv2.getStructuringElement(cv2.MORPH_RECT, (k_sz, k_sz))
            foreground = cv2.morphologyEx(foreground, cv2.MORPH_OPEN, se_rect)

        # Điều chỉnh kích thước hạt giống lõi theo tham số peak_ratio nếu người dùng tinh chỉnh
        if abs(peak_ratio - 0.45) > 0.03 and circles:
            cores = np.zeros_like(gray)
            ratio = float(np.clip(peak_ratio, 0.25, 0.75))
            for x, y, radius in circles:
                cv2.circle(cores, (round(x), round(y)), max(1, round(radius * ratio)), 255, -1)

        separated, cores = split_touching(foreground, cores)
        _, dist_heatmap = render_distance_heatmap(foreground, cores)

    # Trích xuất contours và tinh chỉnh đường kính dưới mức pixel
    grads = precompute_lab_gradients(img_bgr)
    cnts, _ = cv2.findContours(separated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    raw_candidates = []
    min_circ = float(np.clip(min_circularity, 0.45, 0.95))

    for c in cnts:
        area = float(cv2.contourArea(c))
        if area < min_area:
            continue
        perimeter = float(cv2.arcLength(c, True))
        if perimeter <= 1e-3:
            continue
        x, y, w, h = cv2.boundingRect(c)
        circularity = 4.0 * np.pi * area / (perimeter ** 2)
        aspect_ok = (min(w, h) / max(w, h)) >= min(0.83, max(0.72, min_circ + 0.05))
        if circularity < min_circ or not aspect_ok:
            continue

        hull = cv2.convexHull(c)
        hull_area = float(cv2.contourArea(hull))
        solidity = area / max(hull_area, 1.0)

        # Khớp với tâm vành tròn Hough/Peak nếu nằm bên trong contour
        matched = [
            (cx_h, cy_h, r_h)
            for cx_h, cy_h, r_h in circles
            if cv2.pointPolygonTest(c, (float(cx_h), float(cy_h)), False) >= 0
        ]
        if len(matched) == 1:
            cx_init, cy_init, r_init = matched[0]
        else:
            cx_init, cy_init, r_init = estimate_contour_circle(c, separated)

        r_refined = refine_circle_rim(grads, cx_init, cy_init, r_init)
        raw_candidates.append({
            "contour": c,
            "bbox": (int(x), int(y), int(w), int(h)),
            "center": (float(cx_init), float(cy_init)),
            "radius": float(r_refined),
            "raw_radius": float(r_init),
            "area": area,
            "perimeter": perimeter,
            "circularity": circularity,
            "solidity": solidity,
        })

    # Sắp xếp thứ tự đồng xu từ trên xuống dưới, trái sang phải dễ theo dõi
    if raw_candidates:
        med_r = float(np.median([item["radius"] for item in raw_candidates]))
        row_height = max(12.0, med_r * 1.4)
        raw_candidates.sort(key=lambda it: (round(it["center"][1] / row_height), it["center"][0]))

    return {
        "candidates": raw_candidates,
        "preprocessed": preprocessed,
        "foreground": foreground,
        "distance_heatmap": dist_heatmap,
        "cores": cores,
        "separated": separated,
    }
