# Hướng dẫn chạy và nộp bài

Chương trình phân tích địa chỉ tiếng Việt và trả về ba trường: tên đường (`street`), phường/xã (`ward`) và tỉnh/thành phố (`province`). Phần xử lý nằm trong lớp `Solution`; `process()` nhận địa chỉ và trả về kết quả.

## Các tệp

```text
G_01/
├── G_01.ipynb
├── G_01.py
├── README.md
├── test.json
├── list_province.txt
├── list_ward.txt
├── list_street.txt
└── G_01.xlsx
```

## Chạy offline

Chuẩn bị Python 3.10 trở lên cùng `pandas` và `xlsxwriter` trước khi ngắt mạng. Phần phân tích địa chỉ chỉ dùng thư viện chuẩn Python. Hai thư viện trên dùng để lập báo cáo.

Giải nén gói bài nộp. Trong thư mục `G_01` chứa bốn tệp dữ liệu, chạy lệnh sau.

```powershell
python G_01.py
```

Với Jupyter, mở `G_01.ipynb` tại cùng thư mục và chọn **Run All**. Nếu dùng Colab, tải trước `test.json` và ba tệp `list_*.txt` vào thư mục làm việc của phiên chạy. Cả hai phiên bản đọc trực tiếp các tệp tại chỗ và ghi đè báo cáo `G_01.xlsx` mỗi lần chạy.

## Quy tắc xử lý

Khi có nhiều cách viết liền giống nhau, chương trình ưu tiên tên giữ nguyên khoảng trắng. Dấu gạch ngang được giữ nếu cả cụm đã khớp một địa danh. Với dạng như `NgVnLinh`, chương trình tách ở chữ hoa rồi xét lần lượt các từ cùng chữ đầu. Mỗi từ khớp nguyên được 3 điểm, tiền tố được 2 điểm, dãy ký tự còn đúng thứ tự được 1 điểm nếu từ cuối khớp nguyên. Các trọng số được đặt thủ công, không cần huấn luyện hay kết nối mạng.

Lớp `Solution` lập chỉ mục từ ba danh sách đầu vào. Mỗi trường trả về tên theo đúng cách viết trong danh sách tương ứng hoặc chuỗi rỗng nếu không xác định được. Chương trình không kiểm tra địa danh có thuộc cùng một khu vực ngoài thực tế hay không.

Thuật toán dùng quy hoạch động để chọn cách tách địa chỉ và gán mỗi trường tối đa một lần. Khi thiếu dấu phẩy, chương trình thử các vị trí ngắt giữa các từ. Chữ đầu có dấu được ưu tiên trước dạng không dấu, chẳng hạn `ĐH` và `DH` được phân biệt nếu từ điển có cả hai.

Với tên bị mất chữ, chương trình dùng các dãy bit để lọc tên theo vị trí từ và chữ số. Sau đó, mô hình kênh nhiễu đếm số cách giữ lại các ký tự theo đúng thứ tự. Nếu tên gốc có n chữ và đầu vào còn k chữ, điểm dựa trên số cách khớp chia cho số tổ hợp chập k của n, có điều chỉnh theo mức mất chữ giả định. Các trọng số là ước lượng thực nghiệm. Thuật toán không nhận tỷ lệ mất chữ của từng đầu vào.

Nếu nhiều tên cùng khớp mã viết tắt, ba danh sách độc lập có thể không đủ để xác định duy nhất đáp án. Với mã chỉ gồm chữ đầu như `PL` hay `P.L`, chương trình ưu tiên tên trùng địa danh đã nhận diện, sau đó xét độ hiếm và số lượng từ chung, tần suất cụm hai từ đầu, tần suất từ đầu và số lần được nhắc trong tên hẻm, ngõ, ngách hoặc kiệt. Đây là dấu hiệu gợi ý, không xác nhận quan hệ địa lý. Với các dạng khớp khác có cùng chữ đầu, chương trình vẫn xét số lần được nhắc trong tên hẻm trước tần suất từ đầu. Với phường và tỉnh, chương trình chọn theo thứ tự chuỗi.

Nếu bên gọi có dữ liệu quan hệ được phép sử dụng, có thể truyền danh sách các bản ghi `street`, `ward`, `province` qua tham số `address_links` của `Solution`. Thuật toán dùng tên phường và tỉnh đã khớp để lọc các tên đường viết tắt. Luồng chấm mặc định dùng ba danh sách đã cấp và không truyền quan hệ bổ sung. Dữ liệu mô phỏng quan hệ nằm riêng ngoài thư mục bài nộp.

Khi cần xem các tên đường đồng điểm, dùng `solution.street_candidates(address, limit=3)`. Hàm này chỉ phục vụ kiểm tra. Hàm chấm `process()` vẫn trả về một giá trị cho mỗi trường. Với từ rút gọn giữ cả chữ đầu lẫn cuối, điểm khớp dãy ký tự tăng từ 1 lên 1,5.

Khi gặp tên đường sau số nhà hoặc địa danh có tiền tố hành chính, chương trình hạn chế sửa gần đúng nếu các từ đều có vẻ đầy đủ và đã xuất hiện trong từ điển. Quy tắc này có thể bỏ sót lỗi gõ tạo thành một từ hợp lệ.

Khi ít nhất hai trường còn nhiều lựa chọn, thuật toán giữ tối đa tám phương án sau mỗi bước, theo thứ tự tỉnh, phường rồi đường. Điểm của mỗi phương án kết hợp mức khớp từng tên và các từ chung giữa các thành phần. Mỗi địa chỉ được xử lý độc lập.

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
