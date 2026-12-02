# Emotion Studio

Ứng dụng desktop Python nhận diện 7 biểu cảm khuôn mặt từ webcam,
theo dõi khuôn mặt và phân tích kết quả theo phiên. Xử lý trên máy tính,
không lưu ảnh hoặc video mặc định.

## Chức năng

- Video với khung mặt, ID tạm, nhãn cảm xúc và độ tin cậy.
- Làm mượt dự đoán, bắt đầu/kết thúc phiên và lưu SQLite.
- Lịch sử, bộ lọc, biểu đồ tỷ lệ, timeline và xóa phiên có xác nhận.
- Cài đặt khi đang chạy, đo FPS và độ trễ theo phiên.
- Thử kết nối lại camera, chống chạy trùng tiến trình nhận diện.
- Giao diện desktop và công cụ kiểm tra môi trường.

## Cài đặt

Môi trường đã kiểm thử: Windows, Python 3.13.7 64-bit. Cài Python có Tcl/Tk.
Mở PowerShell tại thư mục dự án:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe kiem_tra_he_thong.py
.\.venv\Scripts\python.exe ung_dung.py
```

Sau khi cài, có thể nhấp đúp `CHAY_UNG_DUNG.cmd` để kiểm tra rồi mở ứng dụng.
Camera laptop thường có chỉ số 0; chọn camera khác trong Cài đặt nếu cần.
Mô hình ONNX dùng bởi chương trình nằm trong `models/`.

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

Các kiểm thử tự động không thay thế thử webcam thật, chạy lâu dài hoặc đánh giá
Accuracy/F1 trên tập dữ liệu có nhãn. Kết quả biểu cảm là dự đoán của mô hình,
không phải chẩn đoán tâm lý.

## Dữ liệu cục bộ

`data/` (lịch sử, cài đặt), `outputs/` (báo cáo), `downloads/`, `.venv/` và các
file thông tin xác thực không được đưa lên Git. Ứng dụng tự tạo dữ liệu cục bộ
khi cần. Không thêm lịch sử người dùng vào repository.

Xem [hướng dẫn chi tiết](HUONG_DAN.md) để biết cách vận hành và bàn giao.
