# Hướng dẫn chạy và nộp bài

Chương trình phân tích địa chỉ tiếng Việt và trả về ba trường: tên đường (`street`), phường/xã (`ward`) và tỉnh/thành phố (`province`). Phần xử lý nằm trong lớp `Solution`; `process()` nhận địa chỉ và trả về kết quả.

## Các tệp

```text
Group_01/
├── Group_01.ipynb
├── Group_01.py
├── README.md
├── test.json
├── list_province.txt
├── list_ward.txt
├── list_street.txt
└── Group_01.xlsx
```

`Group_01.ipynb` là notebook để chạy. `Group_01.py` là bản xuất từ Colab để nộp cùng notebook; do có lệnh IPython như `!gdown` và `!pip`, không chạy trực tiếp bằng `python Group_01.py`.

Các tệp dữ liệu gồm:

- `test.json`: bộ địa chỉ public dùng để chạy thử.
- `list_province.txt`, `list_ward.txt`, `list_street.txt`: danh sách địa danh dùng để phân tích địa chỉ.
- `Group_01.xlsx`: báo cáo kết quả được tạo sau khi chạy notebook; đây là báo cáo tiện xem, không phải mã nguồn hay dữ liệu đầu vào.

## Chạy trên Google Colab

1. Mở `Group_01.ipynb` trong Colab.
2. Chọn **Runtime → Run all** hoặc chạy từng cell từ trên xuống.
3. Cell cài đặt yêu cầu `gdown`, `pandas` và `xlsxwriter`.
4. Cell tải dữ liệu lấy `test.json` và ba danh sách địa danh từ Google Drive.
5. Các cell tiếp theo tạo `Solution`, phân tích từng địa chỉ, in điểm và thời gian, rồi lưu báo cáo `Group_01.xlsx`.

Cell tải dữ liệu dùng URL chia sẻ Google Drive. Các tệp trên Drive phải cho phép xem bằng liên kết và phải còn tồn tại trong thời gian chấm. Notebook không cần gắn Drive cá nhân.

## Chạy trên máy có Jupyter

Cài Jupyter và các thư viện cần thiết:

```powershell
python -m pip install jupyter gdown pandas xlsxwriter
```

Mở terminal tại thư mục chứa notebook, sau đó chạy:

```powershell
python -m jupyter notebook
```

Mở `Group_01.ipynb` trong trình duyệt và chạy các cell theo thứ tự. Luồng hiện tại tải dữ liệu bằng `gdown`, nên cần kết nối Internet.

## Yêu cầu chạy không có Internet

Đề bài yêu cầu chương trình chạy trên máy không có Internet. Notebook hiện tại vẫn cài gói và tải dữ liệu bằng lệnh notebook; do đó chưa thể đảm bảo chạy offline như hiện trạng. Muốn chạy offline, các thư viện cần thiết phải có sẵn trên máy, dữ liệu đầu vào phải được cung cấp tại chỗ, và cell tải dữ liệu cần được thay thế hoặc bỏ qua để chương trình đọc các tệp local.

Khi đóng gói mã nguồn và dữ liệu, kèm ba tệp danh sách địa danh. Có thể kèm `test.json` để tự chạy bộ public. Trong quy trình chấm theo Quick start, cell áp chót được thay bằng private test và cell cuối dùng để chấm điểm.

## Định dạng dữ liệu

Mỗi tệp danh sách có một tên địa danh trên mỗi dòng và dùng UTF-8. `test.json` là một mảng các trường hợp, mỗi trường hợp có địa chỉ cùng kết quả mong đợi:

```json
{
  "address": "Đường B5, Phường Hải Châu, Thành phố Đà Nẵng",
  "result": {
    "street": "B5",
    "ward": "Hải Châu",
    "province": "Đà Nẵng"
  }
}
```

## Kết quả đánh giá

Notebook tính độ chính xác cho từng trường, điểm tổng hợp trên thang 10 và thời gian xử lý tối đa/trung bình trên mỗi địa chỉ. Báo cáo Excel có hai trang:

- `summary`: số trường đúng, tổng số trường, điểm và thời gian.
- `details`: địa chỉ, kết quả mong đợi, kết quả dự đoán và các cột đúng/sai.

Giới hạn thời gian cần được xác nhận bằng cách chạy trên bộ dữ liệu và môi trường chấm tương ứng; README không thay cho kết quả đo.

## Nộp bài

Theo Quick start, hãy xóa toàn bộ output khỏi `Group_01.ipynb`, lưu notebook, rồi nộp cả `Group_01.ipynb` và `Group_01.py` trong thư mục tên `Group_01`. Kèm README và các tệp dữ liệu liên quan để gói có thể được kiểm tra đầy đủ. Nếu LMS chỉ nhận một tệp, nén cả thư mục để giữ nguyên cấu trúc.

Không cần nộp `Group_01.xlsx` trừ khi giảng viên yêu cầu; đây là báo cáo tiện xem được tạo khi chạy.

## Lỗi thường gặp

- **`SyntaxError` khi chạy `Group_01.py`:** file được xuất từ notebook và chứa lệnh IPython; mở `Group_01.ipynb` để chạy.
- **`gdown` báo không nhận `--fuzzy`:** phiên bản `gdown` trên máy có thể khác Colab. Lỗi này ảnh hưởng bước tải dữ liệu; không ảnh hưởng thuật toán phân tích địa chỉ. Notebook Colab đang dùng lệnh theo môi trường của nó.
- **`FileNotFoundError`:** kiểm tra các tệp JSON và danh sách địa danh có trong thư mục làm việc trước khi chạy cell đọc dữ liệu.
- **Lỗi giải mã tiếng Việt:** mở dữ liệu văn bản và JSON với mã hóa UTF-8.
