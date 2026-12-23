# G_01 — Phân tách địa chỉ tiếng Việt

Mở `G_01.ipynb` để chạy bài. Phương thức `Solution.process(address)` nhận một địa chỉ và trả về ba trường `street` (đường), `ward` (phường/xã) và `province` (tỉnh/thành phố). Thành phần không xác định được trả về chuỗi rỗng `""`.

## Cấu trúc bài nộp

Tệp nén `G_01.zip` chứa một thư mục gốc duy nhất là `G_01/`. Sau khi giải nén, hệ thống chấm tự động cần tìm thấy cả hai tệp mã nguồn tại `G_01/G_01.ipynb` và `G_01/G_01.py`.

```text
G_01.zip
└── G_01/
    ├── G_01.ipynb
    ├── G_01.py
    ├── G_01.xlsx
    ├── README.md
    ├── list_province.txt
    ├── list_street.txt
    ├── list_ward.txt
    └── test.json
```

Trước khi nộp, kiểm tra `TEAM_NAME = 'G_01'` trong cả hai tệp mã nguồn. Nếu đã chạy lại notebook, chọn **Clear all outputs**, lưu notebook rồi nén lại thư mục `G_01`. Mở ZIP để kiểm tra hai đường dẫn trên và tránh lồng thêm một cấp thư mục.

## Các tệp trong thư mục G_01

| Tệp | Nội dung |
| --- | --- |
| `G_01.ipynb` | Notebook chính, gồm 7 cell từ khai báo tên nhóm đến chấm điểm và xuất báo cáo. |
| `G_01.py` | Bản xuất trực tiếp từ Google Colab. Tệp giữ các lệnh IPython bắt đầu bằng `!`, nên không chạy trực tiếp bằng `python G_01.py`. |
| `list_street.txt` | Danh sách tên đường. |
| `list_ward.txt` | Danh sách tên phường, xã. |
| `list_province.txt` | Danh sách tên tỉnh, thành phố. |
| `test.json` | 200 địa chỉ public cùng đáp án của từng trường. |
| `G_01.xlsx` | Báo cáo kết quả public. Cell 7 ghi đè tệp này sau mỗi lần chạy. |
| `README.md` | Hướng dẫn chạy và đọc kết quả. |

## Chạy public từ kernel mới trong Jupyter

Đặt notebook, `test.json` và ba tệp `list_*.txt` trong cùng thư mục làm việc. Đóng `G_01.xlsx` nếu đang mở.

1. Mở `G_01.ipynb`, chọn **Kernel → Restart Kernel** và chờ kernel sẵn sàng.
2. Chạy lần lượt cell **1 → 2 → 3**. Cell 3 gọi pip để chuẩn bị các thư viện. Nếu vừa cài hoặc cập nhật gói và cần khởi động lại kernel, hãy chạy lại từ cell 1 sau khi khởi động lại.
3. Chạy cell **4 → 5** để nhập thư viện và định nghĩa lớp `Solution`.
4. **Bỏ qua cell 6 khi dùng dữ liệu local.** Không chọn **Run All** vì cell 6 xóa `test.json` rồi tải lại dữ liệu từ Google Drive. Nếu giảng viên thay cell 6 để cấp dữ liệu private, chạy cell thay thế theo hướng dẫn của giảng viên.
5. Chạy nguyên cell **7** để chấm điểm và xuất `G_01.xlsx`.

Khi không có Internet, kernel cần truy cập được NumPy, pandas và XlsxWriter. Nếu thiếu gói, cần có nguồn cài đặt cục bộ. Để pip trong cell 3 và 7 không truy vấn kho trực tuyến, đặt `PIP_NO_INDEX=1` và `PIP_DISABLE_PIP_VERSION_CHECK=1` trong môi trường khởi chạy Jupyter. Gói `gdown` ở cell 3 chỉ phục vụ tải dữ liệu ở cell 6.

## Chạy trên Google Colab có Internet

1. Tải `G_01.ipynb` lên Google Colab và mở trong một phiên mới có sẵn NumPy.
2. Chọn **Runtime → Run all**. Cell 3 cài các gói cần thiết. Cell 6 tải bộ public và ba danh sách địa danh từ Google Drive vào thư mục làm việc. Các tệp trùng tên sẽ bị thay thế.
3. Kiểm tra kết quả dưới cell 7. Trong mục **Files**, tải `G_01.xlsx` về máy trước khi kết thúc phiên.

## Đọc kết quả

Mỗi địa chỉ được chấm độc lập theo ba trường. Với 200 địa chỉ public, cột `total` bằng 600. Điểm trên thang 10 được tính bằng `10 × correct / total`, làm tròn đến hai chữ số thập phân.

- Trang `summary` hiển thị số trường đúng, tổng số trường, điểm, thời gian tối đa và trung bình cho mỗi địa chỉ.
- Trang `details` liệt kê từng địa chỉ, đáp án, dự đoán, kết quả so sánh từng trường và thời gian xử lý.

Thời gian được tính bằng giây cho mỗi lần gọi `process()`, không bao gồm thời gian đọc dữ liệu, khởi tạo lớp hoặc ghi Excel. Giới hạn trung bình là 0,01 giây và giới hạn tối đa là 0,1 giây cho một địa chỉ.
