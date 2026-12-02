# Nhận diện và thống kê cảm xúc webcam

## Cài đặt và bàn giao trên máy Windows khác

Bản đã kiểm thử: Windows, Python 3.13.7 64-bit, NumPy 2.2.6 và
OpenCV 4.12.0.88. Tkinter đi cùng bộ cài Python chính thức (tùy chọn Tcl/Tk).
Sao chép các file mã nguồn, requirements.txt, CHAY_UNG_DUNG.cmd, hướng dẫn
và thư mục models. Không sao chép .venv từ máy cũ; tạo lại trên máy đích:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe kiem_tra_he_thong.py
```

Cần Internet khi cài thư viện. Không cài opencv-python-headless vì ứng dụng
cần cửa sổ video. Thư mục models phải chứa đúng hai file ONNX đang dùng;
công cụ kiểm tra đối chiếu SHA256 với bản đã kiểm thử và thử suy luận giả lập.
Nếu chủ động thay mô hình, cần kiểm tra lại pipeline/nhãn/chuẩn hóa và cập nhật
checksum tham chiếu; không sửa checksum chỉ để bỏ qua lỗi tải file.

Nhấp đúp CHAY_UNG_DUNG.cmd để kiểm tra môi trường và mở giao diện.
File này không tự cài phần mềm hay sửa dữ liệu. Có lỗi FAIL thì dừng để bạn đọc.
Cũng có thể mở trực tiếp bằng lệnh Python như phần dưới.

Thư mục data chứa cài đặt và lịch sử của bạn. Với bản demo mới, không cần chép
data; chương trình tự tạo dữ liệu mới. Muốn giữ lịch sử, đóng ứng dụng trước
khi sao chép data sang máy đích. Không gửi lịch sử thật nếu không cần thiết.

Lưu báo cáo kiểm tra môi trường (không mở camera, không tự phục hồi phiên):

```powershell
.\.venv\Scripts\python.exe kiem_tra_he_thong.py --output outputs\kiem_tra_he_thong.json
.\.venv\Scripts\python.exe -m unittest discover -v
```

Kiểm tra sẵn sàng không thay thế thử webcam, kiểm thử 30 phút và đánh giá
độ chính xác trên tập dữ liệu có nhãn. WARN không chặn chạy; FAIL chặn chạy.

## Mở ứng dụng bằng nút bấm

Giao diện Emotion Studio có thanh điều hướng, trạng thái camera/phiên,
nút bắt đầu nổi bật và màu sắc đồng nhất giữa lịch sử, cài đặt và video.
Ứng dụng bật hỗ trợ HiDPI trên Windows để hạn chế mờ chữ do phóng bitmap.
Bảng số liệu video được vẽ ở kích thước hiển thị, tách khỏi phần ảnh camera;
độ chi tiết thực tế của ảnh vẫn phụ thuộc webcam, ánh sáng và độ phân giải nguồn.

```powershell
.\.venv\Scripts\python.exe ung_dung.py
```

Bấm Mở camera, đợi Camera sẵn sàng rồi bấm Bắt đầu phiên.
Bấm Kết thúc phiên để lưu; mở Lịch sử / kết quả / hiệu năng để xem chi tiết.
Đóng camera sẽ kết thúc và lưu phiên đang chạy. Đóng cửa sổ điều khiển cũng
gửi lệnh đóng camera và đợi tiến trình kết thúc; không cưỡng bức dừng tiến trình.
Các phím tắt trong cửa sổ video vẫn hoạt động và trạng thái nút được cập nhật.

Cài đặt tự áp dụng khi camera đang chạy. Khi dùng cửa sổ điều khiển,
không chạy thêm một bản nhan_dien_cam_xuc.py riêng để tránh tranh chấp camera
và dữ liệu phiên. Một cửa sổ điều khiển chỉ mở một tiến trình camera.

Mở PowerShell tại D:\DOAN_CN. Kết nối DroidCam trước nếu dùng điện thoại.

```powershell
.\.venv\Scripts\python.exe nhan_dien_cam_xuc.py --camera 1
```

Thay 1 bằng chỉ số camera đã hoạt động trên máy bạn.

- Nhấn S trong cửa sổ video để bắt đầu ghi nhận một phiên.
- Nhấn E để kết thúc; bảng bên phải và terminal hiển thị kết quả.
- Nhấn S lần nữa để mở phiên mới.
- Nhấn Q hoặc Esc, hoặc đóng cửa sổ, để kết thúc phiên hiện tại và thoát.

Mặc định lấy tối đa một mẫu mỗi 0,5 giây, confidence tối thiểu 0,5.
Cần ít nhất 5 mẫu hợp lệ để có kết luận. Tỷ lệ tính theo tổng confidence
của từng nhãn chia tổng confidence của tất cả mẫu. Khi hòa điểm cao nhất,
hiển thị Tie thay vì chọn tùy ý.

```powershell
.\.venv\Scripts\python.exe nhan_dien_cam_xuc.py --history
.\.venv\Scripts\python.exe nhan_dien_cam_xuc.py --camera 1 --threshold 0.6 --sample-interval 0.5
```

Lịch sử hiển thị 20 phiên mới nhất trong terminal, thời điểm lưu theo UTC.
Dữ liệu nằm tại data\cam_xuc.sqlite3, không có ảnh/video. Không có khuôn mặt
hoặc confidence thấp thì không ghi mẫu, không tự gán Neutral.

Khi bắt đầu phiên, thống kê chọn khuôn mặt lớn nhất rồi khóa theo ID tạm.
Các khuôn mặt được ghép qua độ chồng lấp khung (IoU), hiển thị ID trên video.
Mất mặt quá 0,8 giây thì ID hết hạn. Nếu mất ID chính, chương trình ngừng
ghi mẫu; nhấn E rồi S để bắt đầu phiên mới. Không tự chuyển sang mặt khác.
ID này không phải danh tính; chuyển động nhanh hoặc giao cắt vẫn có thể
gây ghép nhầm. Nên dùng một người trong khung hình khi đo thống kê.

Xác suất được làm mượt bằng EMA theo thời gian (mặc định 0,4 giây).
Cả confidence gốc và confidence sau làm mượt phải đạt ngưỡng mới ghi mẫu.
Có thể chỉnh bằng --smoothing 0.6 hoặc tắt bằng --smoothing 0.
Các bản ghi mới có face_id; dữ liệu cũ vẫn giữ nguyên, face_id để trống.

Chương trình tự chặn bản nhận diện thứ hai bằng khóa tiến trình trước khi
mở camera hoặc phục hồi dữ liệu. Lịch sử/cài đặt vẫn mở song song được.
Khóa tự nhả khi tiến trình kết thúc; không cần xóa file data\.camera.lock.
Khi khởi động lại,
phiên ACTIVE bị gián đoạn từ lần trước được đánh dấu ERROR.

## Giao diện lịch sử và chi tiết phiên

Nhấn H trong cửa sổ camera hoặc chạy riêng:

```powershell
.\.venv\Scripts\python.exe nhan_dien_cam_xuc.py --history-gui
```

Chọn một phiên trong bảng để xem biểu đồ tỷ lệ, timeline từng mẫu và cấu hình
đã dùng. Có thể lọc trạng thái hoặc ngày YYYY-MM-DD (giờ Việt Nam UTC+7).
Nhấn Lọc / Làm mới để cập nhật phiên vừa kết thúc hoặc dữ liệu đang ghi.
Di chuột vào chấm trên timeline để xem thời gian, nhãn, confidence và ID.
Phiên dài có thanh cuộn ngang. Khoảng không có mẫu được để trống.
Giao diện không dùng camera; các thao tác xem chỉ đọc CSDL và không đánh dấu lỗi
phiên ACTIVE. Các phiên đang chạy hiển thị kết quả tạm thời.

## Cài đặt và xóa phiên

```powershell
.\.venv\Scripts\python.exe nhan_dien_cam_xuc.py --settings
```

Hoặc nhấn K trong cửa sổ camera / bấm Cài đặt trong lịch sử.
Chỉnh chỉ số camera, ngưỡng tin cậy, khoảng lấy mẫu và thời gian làm mượt.
Bấm Lưu cài đặt; giá trị được lưu tại data\cai_dat.json.
Chương trình kiểm tra thay đổi file khoảng mỗi 0,5 giây. Ngưỡng tin cậy,
khoảng lấy mẫu và làm mượt áp dụng từ vòng xử lý tiếp theo, không cần mở lại.
Kết quả chụp trước thời điểm đổi cấu hình không được lấy mẫu theo cấu hình mới.
ID mặt vẫn được giữ khi đổi mức làm mượt, bộ xác suất làm mượt được khởi tạo lại.

Nếu đổi chỉ số camera, phiên đang chạy được kết thúc và lưu trước; worker cũ
được đóng rồi mới mở camera mới. Người dùng cần nhấn Bắt đầu phiên lần nữa.
Nếu worker cũ không dừng được trong thời hạn, chương trình báo lỗi và không
mở camera mới. Camera mới không mở được sẽ thử lại theo cơ chế kết nối lại.

Tham số dòng lệnh vẫn được ưu tiên hơn giá trị đã lưu, kể cả khi đang chạy.
Ví dụ --camera 0 giữ camera 0 dù đổi camera trong cài đặt; chạy ung_dung.py
để điều khiển toàn bộ bằng cài đặt. File lỗi bị bỏ qua, cấu hình cũ tiếp tục dùng.
Khôi phục mặc định chỉ điền lại các ô; bấm Lưu để xác nhận.
Cấu hình ban đầu và lịch sử thay đổi (settings_changes, kèm thời điểm) được
lưu trong metadata phiên. Xem tại tab Cấu hình phiên trong lịch sử.

Trong lịch sử, chọn một phiên đã đóng và bấm Xóa phiên đã chọn.
Hộp xác nhận nêu ID, thời điểm bắt đầu và số bản ghi sẽ xóa. Chọn Không
để hủy. Chọn Có sẽ xóa phiên cùng các mẫu cảm xúc trong một transaction;
thao tác không thể hoàn tác. Phiên ACTIVE bị chặn xóa.

## Xử lý realtime

Camera và AI chạy trong hai worker riêng, mỗi bộ đệm chỉ giữ một frame mới nhất.
AI tự bỏ qua frame cũ nếu xử lý chậm. Chỉ có một khung camera lớn, hiển thị
box/ID/nhãn trên đúng ảnh đã phân tích; bảng bên phải chỉ chứa thông tin.
Tốc độ hình có nhận diện phụ thuộc tốc độ AI. Khi kết quả quá 500 ms, khung
chính trở về video trực tiếp và ẩn box/nhãn cũ. Không còn ô camera nhỏ.

Bảng hiển thị FPS giao diện, FPS camera, tần suất AI, thời gian suy luận và
tuổi kết quả AI (từ lúc chụp). Kết quả cũ quá 500 ms bị ẩn và không lấy mẫu.
Không lấy mẫu lặp lại từ cùng một kết quả. Kết quả chụp trước khi bắt đầu phiên
không được dùng cho phiên mới. Tốc độ thực tế cần đo trên máy chạy; chưa cam kết
đạt các mục tiêu FPS/latency của báo cáo.

Khi mở/đọc camera thất bại, worker đóng handle cũ và thử mở lại tối đa 3 lần,
cách nhau 0,5 giây. Giao diện báo Reconnecting và tạm ngừng ghi mẫu. Khi có
frame mới, camera trở lại trạng thái sẵn sàng. Không tự đổi chỉ số camera;
nếu thiết bị được Windows gán số mới, cần kết thúc và chọn lại trong cài đặt.
Tracking vẫn giữ quy tắc ID hết hạn sau 0,8 giây: nếu mất ID chính trong lúc
ngắt camera, nhấn Kết thúc phiên rồi Bắt đầu phiên để khóa mặt chính lại.

Hết số lần thử hoặc lỗi AI thì kết thúc phiên với trạng thái ERROR.
Driver treo không trả về quá 10 giây cũng được xem là lỗi. Khi thoát, ứng dụng
chờ worker tối đa 2 giây; driver bị treo có thể không dừng ngay và sẽ được đóng
khi tiến trình kết thúc. Ghi SQLite vẫn thực hiện trên luồng chính, đã giảm
tần suất truy vấn thống kê xuống hai lần/giây.

## Đánh giá hiệu năng theo phiên

Chạy camera laptop, nhấn S, giữ mặt trong khung hình khoảng 30–60 giây rồi
nhấn E. Nhấn H và chọn phiên vừa đo, mở tab Hiệu năng.
Phiên kết thúc bằng Q/đóng cửa sổ hoặc lỗi cũng lưu số đo đã thu thập.

Các số đo gồm FPS nguồn hiển thị ước tính theo frame ID, FPS ảnh khác nhau thực sự
được giao diện hiển thị, nhịp làm mới giao diện, số kết quả AI giao diện nhận
mỗi giây, thời gian xử lý AI và độ trễ từ nhận frame đến UI nhận kết quả P50/P95.
Không dùng FPS làm mới giao diện (có thể lặp ảnh) làm FPS hiển thị video.
Độ trễ này không đo thời gian phơi sáng hoặc bộ đệm bên trong driver.

Thời gian xử lý AI bao gồm detection và phân loại các mặt hợp lệ.
Nên đo riêng một mặt và nhiều mặt; phép đo không có mặt không phản ánh chi phí
mô hình cảm xúc. Môi trường OS/CPU/Python/OpenCV, tên mô hình được lưu trong
cấu hình; độ phân giải và số mặt lớn nhất được lưu trong phần hiệu năng.

Chỉ đánh giá ngưỡng tham chiếu khi đo ít nhất 10 giây và có 30 kết quả AI:
video ≥20 FPS, AI ≥10 lần/s, xử lý AI P95 ≤150 ms. PASS chỉ có nghĩa đạt
ba ngưỡng này trong phiên đo, không xác nhận độ chính xác phân loại.
Phiên ngắn hiển thị Chưa đủ dữ liệu. P50/P95 dùng tối đa 3.600 kết quả cuối
để giới hạn bộ nhớ; FPS và số lượng tính cho toàn phiên. Phiên cũ không có
số đo vẫn xem được bình thường. Thống kê hiệu năng lưu khi đóng phiên,
không khôi phục được nếu tiến trình bị tắt cưỡng bức trước lúc lưu.
Kết quả chỉ là dự đoán biểu cảm của mô hình, không phải chẩn đoán.
