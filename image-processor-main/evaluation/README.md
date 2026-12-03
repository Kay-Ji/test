# Đánh giá đếm xu trên bốn ảnh mẫu

Cả hai ảnh gốc có 24 xu theo đếm tay. Hai ảnh bóng đổ giữ nguyên vị trí các xu. Chạy với phép mở 3×3 và diện tích tối thiểu 100 px². Đối chiếu từng khung đầu ra với ảnh gốc: mỗi khung được trả về đều bao đúng một đồng. Trong cả tám lượt, số khung gộp nhiều đồng và số khung thừa đều bằng 0. Các vùng có thể dính ở bước tạo mặt nạ rồi bị loại trước khi xuất khung.

| Ảnh | Xu rời: đúng / sót | Hough + watershed: đúng / sót |
|---|---:|---:|
| Xu rời | 19 / 5 | 24 / 0 |
| Xu rời có bóng | 10 / 14 | 24 / 0 |
| Xu chạm mép | 0 / 24 | 24 / 0 |
| Xu chạm mép có bóng | 0 / 24 | 24 / 0 |

Ảnh đối chiếu bên dưới có ba cột: đầu vào, chế độ xu rời, chế độ Hough và watershed. Từ trên xuống là xu chạm có bóng, xu chạm, xu rời có bóng, xu rời. Ảnh minh họa được thu về cùng kích thước sau khi xử lý.

![Đối chiếu kết quả](doi-chieu.jpg)

## Đo kích thước trên xu lớn–nhỏ

Hai ảnh bổ sung trong static/samples/kich-thuoc là ảnh mô phỏng. Hai bố cục dùng cùng năm đĩa đường kính 64 px và hai đĩa 32 px với họa tiết lấy từ ảnh xu rời. Ở bố cục chạm, mỗi đồng nhỏ tiếp xúc với một đồng lớn. So khớp khung kết quả theo vị trí từng đồng với phép mở 3×3 và diện tích tối thiểu 100 px².

| Trường hợp | Xu thật trong mô hình | Tìm đúng | Sót | Đếm nhầm |
|---|---:|---:|---:|---:|
| Lớn–nhỏ rời | 7 | 7 | 0 | 0 |
| Lớn–nhỏ chạm | 7 | 7 | 0 | 0 |

Ở bố cục chạm, hai đồng nhỏ đo được 30,84 và 31,49 px. Năm đồng lớn đo được từ 60,40 đến 63,40 px. Kích thước lấy từ vành Hough trên thang pixel ảnh đầu vào. Các nhóm sắp tăng dần, đường kính lớn nhất trong nhóm tối đa bằng 110% đường kính nhỏ nhất. Khi chọn đồng chuẩn, hệ số mm/px bằng đường kính thật chia cho đường kính đo trên ảnh của đồng đó.
