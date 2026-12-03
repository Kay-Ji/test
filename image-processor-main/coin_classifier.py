"""
Mô-đun Trích chọn Đặc trưng, Phân loại Đồng xu & Quy đổi Mệnh giá (Classical DSP).

Hỗ trợ 2 nhánh phân loại linh hoạt:
1. Tự động phân cụm không giám sát (Unsupervised DSP Clustering):
   - Theo Kích thước (`auto_size`): Phân cụm 1D theo ngưỡng dung sai hoặc K-Means 1D.
   - Theo Chất liệu / Màu kim loại (`auto_material`): Phân tích không gian màu CIELAB & HSV
     (Bạc/Trắng, Đồng vàng, Đồng đỏ, Lưỡng kim lõi–vành, hoặc Ảnh mức xám).
   - Kết hợp Kích thước + Màu kim loại (`auto_combined`).
2. Quy đổi Mệnh giá & Tính Tổng tiền (`denomination`):
   - Bộ danh mục chuẩn: Tiền xu Việt Nam (`VND`), Hoa Kỳ (`USD`), Châu Âu (`EUR`),
     hoặc bảng mệnh giá tùy chỉnh (`CUSTOM`).
   - Tự động ước lượng hệ số tỉ lệ `mm/px` bằng tối ưu hóa khớp toàn cục (Global Fit)
     trên cả tỉ lệ đường kính và chất liệu kim loại, hoặc hiệu chuẩn theo Đồng chuẩn / Thủ công.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import unicodedata
import zipfile
from typing import Any

import cv2
import numpy as np


# ==============================================================================
# DANH MỤC TIỀN XU CHUẨN (THÔNG SỐ VẬT LÝ THỰC TẾ)
# ==============================================================================
CURRENCY_CATALOGS: dict[str, dict[str, Any]] = {
    "VND": {
        "currency": "VND",
        "symbol": "₫",
        "name": "Tiền xu Việt Nam (NHNN 2003)",
        "coins": [
            {"code": "200d", "name": "200 đồng", "value": 200, "diameter_mm": 20.0, "material": "silver"},
            {"code": "500d", "name": "500 đồng", "value": 500, "diameter_mm": 22.0, "material": "silver"},
            {"code": "1000d", "name": "1.000 đồng", "value": 1000, "diameter_mm": 19.0, "material": "gold"},
            {"code": "2000d", "name": "2.000 đồng", "value": 2000, "diameter_mm": 23.5, "material": "gold"},
            {"code": "5000d", "name": "5.000 đồng", "value": 5000, "diameter_mm": 25.5, "material": "gold"},
        ],
    },
    "USD": {
        "currency": "USD",
        "symbol": "$",
        "name": "Tiền xu Hoa Kỳ (US Coins)",
        "coins": [
            {"code": "10c", "name": "Dime (10¢)", "value": 0.10, "diameter_mm": 17.91, "material": "silver"},
            {"code": "1c", "name": "Penny (1¢)", "value": 0.01, "diameter_mm": 19.05, "material": "copper"},
            {"code": "5c", "name": "Nickel (5¢)", "value": 0.05, "diameter_mm": 21.21, "material": "silver"},
            {"code": "25c", "name": "Quarter (25¢)", "value": 0.25, "diameter_mm": 24.26, "material": "silver"},
        ],
    },
    "EUR": {
        "currency": "EUR",
        "symbol": "€",
        "name": "Tiền xu Châu Âu (Euro Coins)",
        "coins": [
            {"code": "1c", "name": "1 Euro Cent", "value": 0.01, "diameter_mm": 16.25, "material": "copper"},
            {"code": "2c", "name": "2 Euro Cent", "value": 0.02, "diameter_mm": 18.75, "material": "copper"},
            {"code": "10c", "name": "10 Euro Cent", "value": 0.10, "diameter_mm": 19.75, "material": "gold"},
            {"code": "5c", "name": "5 Euro Cent", "value": 0.05, "diameter_mm": 21.25, "material": "copper"},
            {"code": "20c", "name": "20 Euro Cent", "value": 0.20, "diameter_mm": 22.25, "material": "gold"},
            {"code": "1EUR", "name": "1 Euro", "value": 1.00, "diameter_mm": 23.25, "material": "bimetallic"},
            {"code": "50c", "name": "50 Euro Cent", "value": 0.50, "diameter_mm": 24.25, "material": "gold"},
            {"code": "2EUR", "name": "2 Euro", "value": 2.00, "diameter_mm": 25.75, "material": "bimetallic"},
        ],
    },
}

MATERIAL_LABELS: dict[str, str] = {
    "silver": "Kim loại Bạc",
    "gold": "Đồng vàng (Brass)",
    "copper": "Đồng đỏ (Copper)",
    "bimetallic": "Lưỡng kim",
    "gray": "Mức xám",
}

# Bảng màu phân loại tương phản cao (HEX -> tự động đổi sang BGR khi vẽ OpenCV)
CLASS_PALETTE_HEX: list[str] = [
    "#10b981",  # Emerald
    "#f59e0b",  # Amber
    "#38bdf8",  # Sky Blue
    "#f43f5e",  # Rose
    "#a855f7",  # Purple
    "#fb923c",  # Orange
    "#84cc16",  # Lime
    "#ec4899",  # Pink
    "#14b8a6",  # Teal
    "#eab308",  # Yellow
]


def hex_to_bgr(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return (b, g, r)


def to_ascii_badge(text: str) -> str:
    """Chuyển chuỗi tiếng Việt sang nhãn ASCII gọn sạch để vẽ bằng cv2.putText không lỗi font."""
    s = text.replace("đ", "d").replace("Đ", "D").replace("₫", "d").replace("¢", "c").replace("€", "EUR")
    norm = unicodedata.normalize("NFKD", s)
    clean = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return clean.encode("ascii", "ignore").decode("ascii").strip()


def format_currency_value(val: float, currency: str) -> str:
    if currency == "VND":
        return f"{int(round(val)):,} ₫".replace(",", ".")
    if currency == "USD":
        return f"${val:,.2f}"
    if currency == "EUR":
        return f"€{val:,.2f}"
    if abs(val - round(val)) < 1e-4:
        return f"{int(round(val)):,}".replace(",", ".")
    return f"{val:,.2f}"


# ==============================================================================
# TRÍCH CHỌN ĐẶC TRƯNG MÀU SẮC & CHẤT LIỆU KIM LOẠI (CIELAB + HSV)
# ==============================================================================
def check_image_is_grayscale(img_bgr: np.ndarray) -> bool:
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    a = lab[:, :, 1].astype(np.float32) - 128.0
    b = lab[:, :, 2].astype(np.float32) - 128.0
    chroma_p98 = float(np.percentile(np.hypot(a, b), 98))
    return chroma_p98 < 3.5


def extract_material_features(
    img_bgr: np.ndarray,
    lab_img: np.ndarray,
    hsv_img: np.ndarray,
    contour: np.ndarray,
    center: tuple[float, float],
    radius: float,
    is_grayscale_img: bool,
) -> dict[str, Any]:
    """
    Phân tích sắc kim loại của một đồng xu trên vùng đĩa bên trong (r <= 0.82 * R)
    để tránh nhiễu viền nền và bóng đổ. Đồng thời kiểm tra độ lệch sắc độ giữa
    lõi trong (core) và vành ngoài (ring) nhằm phát hiện xu lưỡng kim (Bi-metallic).
    """
    h, w = img_bgr.shape[:2]
    x, y, bw, bh = cv2.boundingRect(contour)
    pad = 2
    x1, y1 = max(0, x - pad), max(0, y - pad)
    x2, y2 = min(w, x + bw + pad), min(h, y + bh + pad)

    sub_bgr = img_bgr[y1:y2, x1:x2]
    sub_lab = lab_img[y1:y2, x1:x2]
    sub_hsv = hsv_img[y1:y2, x1:x2]

    local_cnt = contour - np.array([[[x1, y1]]])
    mask_cnt = np.zeros((y2 - y1, x2 - x1), dtype=np.uint8)
    cv2.drawContours(mask_cnt, [local_cnt], -1, 255, -1)

    yy, xx = np.ogrid[0:(y2 - y1), 0:(x2 - x1)]
    cx_loc, cy_loc = center[0] - x1, center[1] - y1
    dist_map = np.hypot(xx - cx_loc, yy - cy_loc)

    inner_mask = (mask_cnt > 0) & (dist_map <= max(2.0, radius * 0.82))
    if np.count_nonzero(inner_mask) < 9:
        inner_mask = mask_cnt > 0

    lab_pts = sub_lab[inner_mask].astype(np.float32)
    hsv_pts = sub_hsv[inner_mask].astype(np.float32)
    bgr_pts = sub_bgr[inner_mask].astype(np.float32)

    # Lọc bỏ điểm chói sáng gắt (glare) và khe tối sâu nếu đủ mẫu pixel
    if len(lab_pts) >= 25:
        l_vals = lab_pts[:, 0]
        lo, hi = np.percentile(l_vals, 12), np.percentile(l_vals, 92)
        valid = (l_vals >= lo) & (l_vals <= max(hi, lo + 1.0))
        if np.count_nonzero(valid) >= 10:
            lab_pts = lab_pts[valid]
            hsv_pts = hsv_pts[valid]
            bgr_pts = bgr_pts[valid]

    L_med, a_raw, b_raw = np.median(lab_pts, axis=0)
    H_med, S_med, V_med = np.median(hsv_pts, axis=0)
    b_mean, g_mean, r_mean = np.mean(bgr_pts, axis=0)
    swatch_hex = f"#{int(np.clip(r_mean, 0, 255)):02x}{int(np.clip(g_mean, 0, 255)):02x}{int(np.clip(b_mean, 0, 255)):02x}"

    a_star = float(a_raw - 128.0)
    b_star = float(b_raw - 128.0)
    chroma = float(np.hypot(a_star, b_star))

    if is_grayscale_img:
        return {
            "material": "gray",
            "material_label": MATERIAL_LABELS["gray"],
            "is_bimetallic": False,
            "swatch_hex": swatch_hex,
            "lab": [round(float(L_med), 1), round(a_star, 1), round(b_star, 1)],
            "hsv": [round(float(H_med), 1), round(float(S_med), 1), round(float(V_med), 1)],
            "chroma": round(chroma, 2),
        }

    # Kiểm tra cấu trúc Lưỡng kim (Lõi r <= 0.48R so với Vành 0.56R <= r <= 0.85R)
    is_bimetallic = False
    if radius >= 12.0:
        core_m = (mask_cnt > 0) & (dist_map <= radius * 0.48)
        ring_m = (mask_cnt > 0) & (dist_map >= radius * 0.56) & (dist_map <= radius * 0.85)
        if np.count_nonzero(core_m) >= 12 and np.count_nonzero(ring_m) >= 16:
            core_ab = np.median(sub_lab[core_m][:, 1:3].astype(np.float32), axis=0) - 128.0
            ring_ab = np.median(sub_lab[ring_m][:, 1:3].astype(np.float32), axis=0) - 128.0
            c_core = float(np.hypot(core_ab[0], core_ab[1]))
            c_ring = float(np.hypot(ring_ab[0], ring_ab[1]))
            delta_ab = float(np.hypot(core_ab[0] - ring_ab[0], core_ab[1] - ring_ab[1]))
            if delta_ab >= 11.5 and max(c_core, c_ring) >= 13.0 and min(c_core, c_ring) <= 0.62 * max(c_core, c_ring):
                is_bimetallic = True

    if is_bimetallic:
        material = "bimetallic"
    elif float(S_med) < 24.0 or (float(S_med) < 38.0 and chroma < 9.5):
        material = "silver"
    elif (float(H_med) <= 13.5 or float(H_med) >= 165.0) and (a_star >= 5.0 or float(S_med) >= 45.0):
        material = "copper"
    elif a_star >= 8.5 and a_star > 0.48 * max(b_star, 1.0):
        material = "copper"
    elif (13.5 < float(H_med) <= 42.0 and float(S_med) >= 35.0) or b_star >= 8.0:
        material = "gold"
    elif a_star >= 5.5:
        material = "copper"
    else:
        material = "silver"

    return {
        "material": material,
        "material_label": MATERIAL_LABELS[material],
        "is_bimetallic": is_bimetallic,
        "swatch_hex": swatch_hex,
        "lab": [round(float(L_med), 1), round(a_star, 1), round(b_star, 1)],
        "hsv": [round(float(H_med), 1), round(float(S_med), 1), round(float(V_med), 1)],
        "chroma": round(chroma, 2),
    }


# ==============================================================================
# PHÂN CỤM KÍCH THƯỚC 1D (K-MEANS 1D & DUNG SAI KHOẢNG CÁCH)
# ==============================================================================
def kmeans_1d_deterministic(values: list[float], k: int) -> list[int]:
    """Thuật toán K-Means 1 chiều khởi tạo đều theo phân vị (deterministic, không ngẫu nhiên)."""
    n = len(values)
    if n == 0:
        return []
    k = max(1, min(k, n))
    if k == 1:
        return [0] * n

    arr = np.array(values, dtype=np.float64)
    quantiles = np.linspace(0.5 / k, 1.0 - 0.5 / k, k)
    centers = np.quantile(arr, quantiles)

    labels = np.zeros(n, dtype=int)
    for _ in range(30):
        dists = np.abs(arr[:, None] - centers[None, :])
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for c_idx in range(k):
            pts = arr[labels == c_idx]
            if len(pts) > 0:
                centers[c_idx] = np.mean(pts)

    # Sắp xếp lại nhãn cụm từ nhỏ đến lớn theo tâm cụm
    order = np.argsort(centers)
    remap = {int(old_c): int(new_c) for new_c, old_c in enumerate(order)}
    return [remap[int(lb)] for lb in labels]


def cluster_diameters_adaptive(diameters: list[float], tolerance: float = 0.10, fixed_k: int = 0) -> list[int]:
    """
    Phân nhóm kích thước đồng xu:
    - Nếu `fixed_k > 0`: dùng K-Means 1D với đúng `fixed_k` nhóm.
    - Nếu `fixed_k == 0`: gom nhóm thích nghi theo dung sai tương đối `tolerance`
      rồi tinh chỉnh tâm cụm bằng K-Means 1D để ranh giới giữa các cỡ xu tối ưu nhất.
    """
    n = len(diameters)
    if n == 0:
        return []
    if fixed_k > 0:
        return kmeans_1d_deterministic(diameters, fixed_k)

    tol = float(np.clip(tolerance, 0.03, 0.35))
    sorted_vals = sorted(diameters)
    groups: list[list[float]] = [[sorted_vals[0]]]

    for d in sorted_vals[1:]:
        cur_group = groups[-1]
        g_min = cur_group[0]
        g_mean = float(np.mean(cur_group))
        # Tách nhóm mới nếu vượt quá ngưỡng so với phần tử nhỏ nhất cụm hoặc tâm cụm
        if d > g_min * (1.0 + tol * 1.35) or d > g_mean * (1.0 + tol):
            groups.append([d])
        else:
            cur_group.append(d)

    k_est = len(groups)
    if k_est <= 1:
        return [0] * n

    centers = np.array([np.mean(g) for g in groups], dtype=np.float64)
    arr = np.array(diameters, dtype=np.float64)
    labels = np.argmin(np.abs(arr[:, None] - centers[None, :]), axis=1)

    for _ in range(15):
        for c_idx in range(k_est):
            pts = arr[labels == c_idx]
            if len(pts) > 0:
                centers[c_idx] = np.mean(pts)
        labels = np.argmin(np.abs(arr[:, None] - centers[None, :]), axis=1)

    # Gộp các cụm liền kề nếu khoảng cách giữa 2 tâm cụm nhỏ hơn ngưỡng dung sai
    while len(centers) > 1:
        order_tmp = np.argsort(centers)
        sorted_c = centers[order_tmp]
        rel_gaps = (sorted_c[1:] - sorted_c[:-1]) / np.maximum(sorted_c[:-1], 1e-6)
        min_idx = int(np.argmin(rel_gaps))
        if rel_gaps[min_idx] <= tol * 1.15:
            keep = np.delete(sorted_c, min_idx + 1)
            keep[min_idx] = 0.5 * (sorted_c[min_idx] + sorted_c[min_idx + 1])
            centers = keep
            labels = np.argmin(np.abs(arr[:, None] - centers[None, :]), axis=1)
            for c_idx in range(len(centers)):
                pts = arr[labels == c_idx]
                if len(pts) > 0:
                    centers[c_idx] = np.mean(pts)
            labels = np.argmin(np.abs(arr[:, None] - centers[None, :]), axis=1)
        else:
            break

    order = np.argsort(centers)
    remap = {int(old_c): int(new_c) for new_c, old_c in enumerate(order)}
    return [remap[int(lb)] for lb in labels]


def size_tier_names(num_tiers: int) -> list[str]:
    if num_tiers <= 1:
        return ["Cỡ đồng nhất"]
    if num_tiers == 2:
        return ["Xu nhỏ", "Xu lớn"]
    if num_tiers == 3:
        return ["Xu nhỏ", "Xu vừa", "Xu lớn"]
    if num_tiers == 4:
        return ["Xu rất nhỏ", "Xu nhỏ", "Xu vừa", "Xu lớn"]
    return [f"Cỡ {i + 1}" for i in range(num_tiers)]


# ==============================================================================
# HIỆU CHUẨN TỈ LỆ MM/PX & PHÂN LOẠI MỆNH GIÁ
# ==============================================================================
def _material_mismatch_cost(coin_mat: str, target_mat: str) -> float:
    """Chi phí phạt khi chất liệu kim loại đo được khác với mệnh giá trong danh mục."""
    if coin_mat == "gray" or not target_mat or target_mat == "any":
        return 0.0
    if coin_mat == target_mat:
        return 0.0
    # Đồng vàng và đồng đỏ có thể hơi ngả sang nhau dưới đèn vàng ấm -> phạt vừa phải
    if {coin_mat, target_mat} == {"gold", "copper"}:
        return 0.065
    return 0.14


def calibrate_scale_mm_per_px(
    coins: list[dict[str, Any]],
    catalog_coins: list[dict[str, Any]],
    scale_mode: str = "auto",
    ref_coin_id: int = 0,
    ref_diameter_mm: float = 0.0,
    manual_mm_per_px: float = 0.0,
) -> tuple[float, str, str | None]:
    """
    Xác định hệ số quy đổi `mm / px`:
    - `manual`: dùng trực tiếp hệ số người dùng nhập.
    - `reference`: tính từ đồng xu chuẩn `#ref_coin_id` và đường kính `ref_diameter_mm`.
    - `auto`: thử nghiệm tất cả giả thuyết khớp cụm kích thước với danh mục mệnh giá,
      chọn hệ số `mm/px` cực tiểu hóa tổng sai số đường kính tương đối + độ lệch màu kim loại.
    """
    if not coins or not catalog_coins:
        return 0.0, "Chưa đủ dữ liệu", None

    if scale_mode == "manual" and manual_mm_per_px > 0:
        return float(manual_mm_per_px), f"Nhập thủ công ({manual_mm_per_px:.4f} mm/px)", None

    if scale_mode == "reference" and ref_coin_id > 0 and ref_diameter_mm > 0:
        ref_coin = next((c for c in coins if c["id"] == ref_coin_id), None)
        if ref_coin and ref_coin["diameter_px"] > 0:
            scale = float(ref_diameter_mm) / float(ref_coin["diameter_px"])
            return scale, f"Theo đồng chuẩn #{ref_coin_id} ({ref_diameter_mm:.2f} mm)", None

    # Tự động ước lượng tỉ lệ tối ưu (Auto Global-Fit Matching)
    diameters = [float(c["diameter_px"]) for c in coins]
    size_clusters = cluster_diameters_adaptive(diameters, tolerance=0.07)
    num_size_clusters = len(set(size_clusters))

    cluster_reps: list[tuple[float, str]] = []
    for cid in sorted(set(size_clusters)):
        members = [c for c, lb in zip(coins, size_clusters) if lb == cid]
        med_px = float(np.median([m["diameter_px"] for m in members]))
        mats = [m["material"] for m in members]
        rep_mat = max(set(mats), key=mats.count)
        cluster_reps.append((med_px, rep_mat))

    candidate_scales: list[float] = []
    for med_px, _ in cluster_reps:
        if med_px <= 0:
            continue
        for cat in catalog_coins:
            candidate_scales.append(float(cat["diameter_mm"]) / med_px)

    best_scale = candidate_scales[0]
    best_loss = float("inf")

    for s_init in candidate_scales:
        # Tinh chỉnh s bằng bình phương tối thiểu có trọng số sau bước gán thử
        s = s_init
        for _ in range(2):
            num_sum = 0.0
            den_sum = 0.0
            for c in coins:
                d_px = float(c["diameter_px"])
                d_mm = d_px * s
                best_cat = min(
                    catalog_coins,
                    key=lambda cat: abs(d_mm - float(cat["diameter_mm"])) / float(cat["diameter_mm"])
                    + _material_mismatch_cost(c["material"], cat.get("material", "any")),
                )
                target_mm = float(best_cat["diameter_mm"])
                num_sum += d_px * target_mm
                den_sum += d_px * d_px
            if den_sum > 0:
                s = num_sum / den_sum

        loss = 0.0
        for c in coins:
            d_mm = float(c["diameter_px"]) * s
            costs = [
                (abs(d_mm - float(cat["diameter_mm"])) / float(cat["diameter_mm"])) ** 2
                + (_material_mismatch_cost(c["material"], cat.get("material", "any"))) ** 2
                for cat in catalog_coins
            ]
            loss += min(costs)

        if loss < best_loss:
            best_loss = loss
            best_scale = s

    warning = None
    if num_size_clusters <= 1:
        is_gray = all(c["material"] == "gray" for c in coins)
        warning = (
            "Tất cả đồng xu trong ảnh có kích thước tương đương nhau"
            + (" và ảnh là mức xám" if is_gray else "")
            + ". Hãy chọn 'Hiệu chuẩn theo Đồng chuẩn' nếu muốn chốt chính xác mệnh giá thực tế."
        )

    return float(best_scale), f"Tự động khớp tỉ lệ ({best_scale:.4f} mm/px)", warning


def parse_catalog(currency_preset: str, custom_catalog_json: str = "") -> dict[str, Any]:
    preset = (currency_preset or "VND").upper()
    if preset == "CUSTOM" and custom_catalog_json.strip():
        try:
            raw = json.loads(custom_catalog_json)
            items = raw.get("coins", raw) if isinstance(raw, dict) else raw
            cleaned = []
            for idx, it in enumerate(items):
                diam = float(it.get("diameter_mm", 20.0))
                if diam <= 0:
                    continue
                val = float(it.get("value", 0))
                name = str(it.get("name") or f"Loại {idx + 1}")
                code = str(it.get("code") or to_ascii_badge(name)[:8] or f"C{idx + 1}")
                mat = str(it.get("material") or "any")
                cleaned.append({
                    "code": code,
                    "name": name,
                    "value": val,
                    "diameter_mm": diam,
                    "material": mat,
                })
            if cleaned:
                currency_code = raw.get("currency", "CUSTOM") if isinstance(raw, dict) else "CUSTOM"
                return {
                    "currency": currency_code,
                    "symbol": "",
                    "name": "Bảng mệnh giá tùy chỉnh",
                    "coins": cleaned,
                }
        except Exception:
            pass
    return CURRENCY_CATALOGS.get(preset, CURRENCY_CATALOGS["VND"])


# ==============================================================================
# BỘ PHÂN LOẠI TỔNG HỢP & TẠO ẢNH KẾT QUẢ
# ==============================================================================
def classify_and_annotate_coins(
    img_bgr: np.ndarray,
    seg_result: dict[str, Any],
    source_scale: float = 1.0,
    classify_mode: str = "auto_combined",
    currency_preset: str = "VND",
    custom_catalog_json: str = "",
    scale_mode: str = "auto",
    ref_coin_id: int = 0,
    ref_diameter_mm: float = 0.0,
    manual_mm_per_px: float = 0.0,
    size_tolerance: float = 0.10,
    num_clusters: int = 0,
) -> dict[str, Any]:
    """
    Trích xuất đặc trưng hình học & màu sắc, thực hiện phân loại đồng xu,
    tính tổng số lượng / mệnh giá, và vẽ ảnh đánh dấu trực quan theo từng nhóm màu.
    """
    candidates = seg_result["candidates"]
    is_gray_img = check_image_is_grayscale(img_bgr)
    lab_img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    hsv_img = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2HSV)
    b_ch, g_ch, r_ch = cv2.split(img_bgr)

    coins: list[dict[str, Any]] = []
    for idx, cand in enumerate(candidates, start=1):
        c = cand["contour"]
        x, y, w, h = cand["bbox"]
        cx, cy = cand["center"]
        radius = cand["radius"]
        diam_px = float(2.0 * radius * source_scale)
        area_px = float(cand["area"] * (source_scale ** 2))
        perim_px = float(cand["perimeter"] * source_scale)

        mat_info = extract_material_features(
            img_bgr, lab_img, hsv_img, c, (cx, cy), radius, is_gray_img
        )

        # Cắt ảnh PNG nền trong suốt cho từng đồng xu
        mask_single = np.zeros(img_bgr.shape[:2], dtype=np.uint8)
        cv2.drawContours(mask_single, [c], -1, 255, -1)
        pad = 2
        x1, y1 = max(0, x - pad), max(0, y - pad)
        x2, y2 = min(img_bgr.shape[1], x + w + pad), min(img_bgr.shape[0], y + h + pad)
        crop_bgra = cv2.merge([
            b_ch[y1:y2, x1:x2],
            g_ch[y1:y2, x1:x2],
            r_ch[y1:y2, x1:x2],
            mask_single[y1:y2, x1:x2],
        ])
        ok, buf = cv2.imencode(".png", crop_bgra)
        crop_b64 = "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode() if ok else ""

        coins.append({
            "id": idx,
            "center_px": [round(cx * source_scale, 1), round(cy * source_scale, 1)],
            "_draw_center": (cx, cy),
            "_draw_radius": radius,
            "bbox": [int(round(x * source_scale)), int(round(y * source_scale)),
                     int(round(w * source_scale)), int(round(h * source_scale))],
            "diameter_px": round(diam_px, 2),
            "diameter_mm": None,
            "area_px": round(area_px, 1),
            "perimeter_px": round(perim_px, 1),
            "circularity": round(float(cand["circularity"]), 3),
            "solidity": round(float(cand["solidity"]), 3),
            "material": mat_info["material"],
            "material_label": mat_info["material_label"],
            "is_bimetallic": mat_info["is_bimetallic"],
            "swatch_hex": mat_info["swatch_hex"],
            "lab": mat_info["lab"],
            "hsv": mat_info["hsv"],
            "chroma": mat_info["chroma"],
            "image": crop_b64,
            "_crop_png_bytes": buf.tobytes() if ok else b"",
        })

    scale_mm_per_px: float | None = None
    scale_source = "Đo theo pixel ảnh gốc"
    calibration_warning: str | None = None
    total_value: float | None = None
    formatted_total_value: str | None = None
    currency_code: str | None = None
    catalog_used: list[dict[str, Any]] | None = None

    # Nếu người dùng có cung cấp tỉ lệ mm ở chế độ tự động (tùy chọn), vẫn tính mm hỗ trợ
    if classify_mode != "denomination":
        if scale_mode == "manual" and manual_mm_per_px > 0:
            scale_mm_per_px = float(manual_mm_per_px)
            scale_source = f"Tỉ lệ thủ công ({scale_mm_per_px:.4f} mm/px)"
        elif scale_mode == "reference" and ref_coin_id > 0 and ref_diameter_mm > 0:
            rc = next((it for it in coins if it["id"] == ref_coin_id), None)
            if rc and rc["diameter_px"] > 0:
                scale_mm_per_px = float(ref_diameter_mm) / float(rc["diameter_px"])
                scale_source = f"Theo đồng chuẩn #{ref_coin_id} ({ref_diameter_mm:.2f} mm)"

    classes_map: dict[str, dict[str, Any]] = {}

    if coins:
        if classify_mode == "denomination":
            cat_bundle = parse_catalog(currency_preset, custom_catalog_json)
            catalog_coins = cat_bundle["coins"]
            catalog_used = catalog_coins
            currency_code = cat_bundle["currency"]

            scale_val, scale_source, calibration_warning = calibrate_scale_mm_per_px(
                coins,
                catalog_coins,
                scale_mode=scale_mode,
                ref_coin_id=ref_coin_id,
                ref_diameter_mm=ref_diameter_mm,
                manual_mm_per_px=manual_mm_per_px,
            )
            scale_mm_per_px = scale_val if scale_val > 0 else None

            # Cấp màu cố định theo thứ tự mệnh giá trong catalog
            cat_colors = {
                cat["code"]: CLASS_PALETTE_HEX[i % len(CLASS_PALETTE_HEX)]
                for i, cat in enumerate(catalog_coins)
            }
            unknown_color = "#94a3b8"

            running_total = 0.0
            for c in coins:
                d_mm = float(c["diameter_px"]) * (scale_mm_per_px or 0.0)
                c["diameter_mm"] = round(d_mm, 2) if scale_mm_per_px else None

                best_cat = None
                best_score = float("inf")
                best_rel_err = 1.0
                for cat in catalog_coins:
                    rel_err = abs(d_mm - float(cat["diameter_mm"])) / max(float(cat["diameter_mm"]), 1e-3)
                    mat_pen = _material_mismatch_cost(c["material"], cat.get("material", "any"))
                    score = rel_err + mat_pen
                    if score < best_score:
                        best_score = score
                        best_cat = cat
                        best_rel_err = rel_err

                if best_cat is not None and best_rel_err <= 0.20:
                    cid = f"denom_{best_cat['code']}"
                    label = best_cat["name"]
                    short_code = best_cat["code"]
                    color_hex = cat_colors[best_cat["code"]]
                    u_val = float(best_cat["value"])
                    conf = max(50, min(99, int(round((1.0 - best_score * 1.4) * 100))))
                else:
                    cid = "denom_unknown"
                    label = "Chưa khớp mệnh giá"
                    short_code = "Khac"
                    color_hex = unknown_color
                    u_val = 0.0
                    conf = max(15, int(round((1.0 - min(best_rel_err, 0.8)) * 60)))

                c["class_id"] = cid
                c["class_label"] = label
                c["short_code"] = short_code
                c["class_color"] = color_hex
                c["unit_value"] = u_val
                c["confidence"] = conf
                running_total += u_val

                if cid not in classes_map:
                    classes_map[cid] = {
                        "class_id": cid,
                        "label": label,
                        "short_code": short_code,
                        "color_hex": color_hex,
                        "unit_value": u_val,
                        "sort_key": u_val if cid != "denom_unknown" else 1e12,
                        "members": [],
                    }
                classes_map[cid]["members"].append(c)

            total_value = round(running_total, 4)
            formatted_total_value = format_currency_value(running_total, currency_code)

        elif classify_mode == "auto_material":
            mat_order = ["silver", "gold", "copper", "bimetallic", "gray"]
            mat_short = {
                "silver": "Bac",
                "gold": "Vang",
                "copper": "Dong-Do",
                "bimetallic": "Luong-Kim",
                "gray": "Xam",
            }
            mat_colors = {
                "silver": "#38bdf8",
                "gold": "#f59e0b",
                "copper": "#f43f5e",
                "bimetallic": "#a855f7",
                "gray": "#10b981",
            }
            for c in coins:
                if scale_mm_per_px:
                    c["diameter_mm"] = round(float(c["diameter_px"]) * scale_mm_per_px, 2)
                m = c["material"]
                cid = f"mat_{m}"
                label = c["material_label"]
                short_code = mat_short.get(m, "Xu")
                color_hex = mat_colors.get(m, "#10b981")

                c["class_id"] = cid
                c["class_label"] = label
                c["short_code"] = short_code
                c["class_color"] = color_hex
                c["unit_value"] = None
                c["confidence"] = 95

                if cid not in classes_map:
                    classes_map[cid] = {
                        "class_id": cid,
                        "label": label,
                        "short_code": short_code,
                        "color_hex": color_hex,
                        "unit_value": None,
                        "sort_key": mat_order.index(m) if m in mat_order else 99,
                        "members": [],
                    }
                classes_map[cid]["members"].append(c)

        else:  # "auto_size" hoặc "auto_combined"
            diameters = [float(c["diameter_px"]) for c in coins]
            size_labels = cluster_diameters_adaptive(diameters, tolerance=size_tolerance, fixed_k=num_clusters)
            num_tiers = len(set(size_labels))
            tier_titles = size_tier_names(num_tiers)

            distinct_mats = {c["material"] for c in coins}
            use_mat_split = (classify_mode == "auto_combined") and (len(distinct_mats) > 1) and ("gray" not in distinct_mats)

            combo_keys: list[tuple[int, str]] = []
            for c, s_idx in zip(coins, size_labels):
                key = (s_idx, c["material"] if use_mat_split else "all")
                if key not in combo_keys:
                    combo_keys.append(key)
            combo_keys.sort(key=lambda kv: (kv[0], kv[1]))
            color_lookup = {
                kv: CLASS_PALETTE_HEX[i % len(CLASS_PALETTE_HEX)]
                for i, kv in enumerate(combo_keys)
            }

            mat_short_map = {
                "silver": "Bac",
                "gold": "Vang",
                "copper": "Dong",
                "bimetallic": "2-Kim",
            }

            for c, s_idx in zip(coins, size_labels):
                if scale_mm_per_px:
                    c["diameter_mm"] = round(float(c["diameter_px"]) * scale_mm_per_px, 2)
                m_key = c["material"] if use_mat_split else "all"
                kv = (s_idx, m_key)
                color_hex = color_lookup[kv]
                t_name = tier_titles[s_idx]

                if use_mat_split:
                    label = f"{t_name} · {c['material_label']}"
                    short_code = f"S{s_idx + 1}-{mat_short_map.get(m_key, 'Xu')}"
                    cid = f"size_{s_idx}_{m_key}"
                else:
                    label = t_name
                    short_code = f"S{s_idx + 1}-{to_ascii_badge(t_name).replace('Xu ', '')}" if num_tiers > 1 else "Dong-Nhat"
                    cid = f"size_{s_idx}"

                c["class_id"] = cid
                c["class_label"] = label
                c["short_code"] = short_code
                c["class_color"] = color_hex
                c["unit_value"] = None
                c["confidence"] = 96

                if cid not in classes_map:
                    classes_map[cid] = {
                        "class_id": cid,
                        "label": label,
                        "short_code": short_code,
                        "color_hex": color_hex,
                        "unit_value": None,
                        "sort_key": combo_keys.index(kv),
                        "members": [],
                    }
                classes_map[cid]["members"].append(c)

    # Tổng hợp bảng phân loại theo thứ tự hợp lý
    classes_summary: list[dict[str, Any]] = []
    total_count = len(coins)
    for grp in sorted(classes_map.values(), key=lambda g: g["sort_key"]):
        members = grp["members"]
        cnt = len(members)
        px_vals = [float(m["diameter_px"]) for m in members]
        mm_vals = [float(m["diameter_mm"]) for m in members if m["diameter_mm"] is not None]
        mats = [m["material_label"] for m in members]
        dom_mat = max(set(mats), key=mats.count)
        u_val = grp["unit_value"]
        subtotal = round(u_val * cnt, 4) if u_val is not None else None

        classes_summary.append({
            "class_id": grp["class_id"],
            "label": grp["label"],
            "short_code": grp["short_code"],
            "color_hex": grp["color_hex"],
            "count": cnt,
            "percentage": round(cnt * 100.0 / max(total_count, 1), 1),
            "min_diameter_px": round(min(px_vals), 2),
            "max_diameter_px": round(max(px_vals), 2),
            "mean_diameter_px": round(float(np.mean(px_vals)), 2),
            "mean_diameter_mm": round(float(np.mean(mm_vals)), 2) if mm_vals else None,
            "material_label": dom_mat,
            "unit_value": u_val,
            "subtotal_value": subtotal,
            "formatted_subtotal": format_currency_value(subtotal, currency_code or "") if subtotal is not None else None,
            "coin_ids": [m["id"] for m in members],
        })

    annotated = draw_classified_coins(img_bgr, coins)

    diam_all = [float(c["diameter_px"]) for c in coins]
    summary = {
        "total_coins": total_count,
        "num_classes": len(classes_summary),
        "classify_mode": classify_mode,
        "is_grayscale_image": is_gray_img,
        "currency": currency_code,
        "total_value": total_value,
        "formatted_total_value": formatted_total_value,
        "scale_mm_per_px": round(scale_mm_per_px, 5) if scale_mm_per_px else None,
        "scale_source": scale_source,
        "calibration_warning": calibration_warning,
        "min_diameter_px": round(min(diam_all), 2) if diam_all else 0.0,
        "max_diameter_px": round(max(diam_all), 2) if diam_all else 0.0,
        "mean_diameter_px": round(float(np.mean(diam_all)), 2) if diam_all else 0.0,
        "catalog": catalog_used,
    }

    return {
        "coins": coins,
        "classes": classes_summary,
        "summary": summary,
        "annotated": annotated,
    }


def draw_classified_coins(img_bgr: np.ndarray, coins: list[dict[str, Any]]) -> np.ndarray:
    """Vẽ vành tròn chống răng cưa, tâm xu và nhãn màu phân loại trực tiếp lên ảnh."""
    canvas = img_bgr.copy()
    h, w = canvas.shape[:2]
    font_scale = max(0.38, min(0.62, min(h, w) / 720.0))
    ring_thick = max(2, int(round(min(h, w) / 220.0)))

    # Lớp phủ làm nổi nhẹ phần mặt xu theo màu phân loại
    overlay = canvas.copy()
    for c in coins:
        cx, cy = c["_draw_center"]
        r = c["_draw_radius"]
        bgr = hex_to_bgr(c["class_color"])
        cv2.circle(overlay, (int(round(cx)), int(round(cy))), int(round(r)), bgr, -1, cv2.LINE_AA)
    canvas = cv2.addWeighted(overlay, 0.14, canvas, 0.86, 0)

    # Vẽ đường tròn bao và nhãn chữ rõ nét
    for c in coins:
        cx, cy = c["_draw_center"]
        r = c["_draw_radius"]
        icx, icy, ir = int(round(cx)), int(round(cy)), int(round(r))
        bgr = hex_to_bgr(c["class_color"])

        # Viền tối mỏng bên ngoài giúp nổi bật trên cả nền sáng chói lẫn nền tối
        cv2.circle(canvas, (icx, icy), ir + 1, (15, 18, 25), ring_thick + 1, cv2.LINE_AA)
        cv2.circle(canvas, (icx, icy), ir, bgr, ring_thick, cv2.LINE_AA)
        cv2.circle(canvas, (icx, icy), 2, (255, 255, 255), -1, cv2.LINE_AA)

        badge_txt = to_ascii_badge(f"#{c['id']} {c['short_code']}")
        (tw, th), baseline = cv2.getTextSize(badge_txt, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)

        bx = int(np.clip(icx - tw // 2 - 4, 2, max(2, w - tw - 10)))
        by = icy - ir - 6
        if by - th - 6 < 2:
            by = min(h - 4, icy + th // 2)

        cv2.rectangle(canvas, (bx, by - th - 5), (bx + tw + 8, by + baseline + 2), (18, 21, 30), -1)
        cv2.rectangle(canvas, (bx, by - th - 5), (bx + tw + 8, by + baseline + 2), bgr, 1, cv2.LINE_AA)
        cv2.putText(
            canvas,
            badge_txt,
            (bx + 4, by - 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            (248, 250, 252),
            1,
            cv2.LINE_AA,
        )

    return canvas


def build_coins_zip_archive(
    annotated_bgr: np.ndarray,
    separated_mask: np.ndarray,
    distance_heatmap: np.ndarray,
    coins: list[dict[str, Any]],
    classes: list[dict[str, Any]],
    summary: dict[str, Any],
) -> bytes:
    """Đóng gói ZIP gồm ảnh kết quả, bản đồ khoảng cách, mặt nạ, CSV báo cáo và thư mục ảnh PNG từng loại xu."""
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        ok_ann, buf_ann = cv2.imencode(".png", annotated_bgr)
        if ok_ann:
            zf.writestr("01_anh_ket_qua_phan_loai.png", buf_ann.tobytes())

        ok_dist, buf_dist = cv2.imencode(".png", distance_heatmap)
        if ok_dist:
            zf.writestr("02_ban_do_khoang_cach_watershed.png", buf_dist.tobytes())

        ok_mask, buf_mask = cv2.imencode(".png", separated_mask)
        if ok_mask:
            zf.writestr("03_mat_na_tach_xu.png", buf_mask.tobytes())

        # Xuất báo cáo CSV có BOM UTF-8 để mở trực tiếp bằng Microsoft Excel tiếng Việt
        csv_buf = io.StringIO()
        csv_buf.write("\ufeff")
        writer = csv.writer(csv_buf)
        writer.writerow(["=== TONG HOP PHAN LOAI DONG XU ==="])
        writer.writerow(["Tong so dong xu", summary.get("total_coins", 0)])
        writer.writerow(["So nhom phan loai", summary.get("num_classes", 0)])
        if summary.get("formatted_total_value"):
            writer.writerow(["Tong gia tri", summary["formatted_total_value"]])
        if summary.get("scale_mm_per_px"):
            writer.writerow(["He so ti le (mm/px)", summary["scale_mm_per_px"], summary.get("scale_source", "")])
        writer.writerow([])

        writer.writerow([
            "Nhom / Loai xu",
            "So luong",
            "Ti le (%)",
            "Duong kinh TB (px)",
            "Duong kinh TB (mm)",
            "Chat lieu kim loai",
            "Don gia",
            "Thanh tien",
        ])
        for cls in classes:
            writer.writerow([
                cls["label"],
                cls["count"],
                cls["percentage"],
                cls["mean_diameter_px"],
                cls["mean_diameter_mm"] if cls["mean_diameter_mm"] is not None else "",
                cls["material_label"],
                cls["unit_value"] if cls["unit_value"] is not None else "",
                cls["formatted_subtotal"] or "",
            ])
        writer.writerow([])

        writer.writerow([
            "ID",
            "Phan loai",
            "Duong kinh (px)",
            "Duong kinh (mm)",
            "Dien tich (px2)",
            "Chu vi (px)",
            "Do tron (Circularity)",
            "Chat lieu",
            "Tam X (px)",
            "Tam Y (px)",
            "Do tin cay (%)",
        ])
        for c in coins:
            writer.writerow([
                f"#{c['id']}",
                c["class_label"],
                c["diameter_px"],
                c["diameter_mm"] if c["diameter_mm"] is not None else "",
                c["area_px"],
                c["perimeter_px"],
                c["circularity"],
                c["material_label"],
                c["center_px"][0],
                c["center_px"][1],
                c["confidence"],
            ])

        zf.writestr("04_bao_cao_thong_ke_dong_xu.csv", csv_buf.getvalue().encode("utf-8"))

        # Lưu từng đồng xu PNG nền trong suốt vào thư mục riêng của từng loại
        for c in coins:
            folder_slug = to_ascii_badge(c["short_code"]).replace(" ", "_") or "Loai"
            png_bytes = c.get("_crop_png_bytes", b"")
            if png_bytes:
                zf.writestr(f"anh_cat_tung_xu/{folder_slug}/xu_{c['id']:02d}_{c['diameter_px']:.1f}px.png", png_bytes)

    return mem.getvalue()
