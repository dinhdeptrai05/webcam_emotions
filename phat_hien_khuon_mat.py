"""Phát hiện khuôn mặt trực diện từ webcam bằng Haar Cascade của OpenCV."""
import argparse
from pathlib import Path
import sys
import time

import cv2


MODEL = Path(__file__).resolve().parent / "models" / "haarcascade_frontalface_default.xml"


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Phát hiện khuôn mặt bằng webcam")
    parser.add_argument("--camera", type=int, default=0, help="Chỉ số camera, mặc định là 0")
    args = parser.parse_args()

    if not MODEL.is_file():
        print(f"Thiếu tệp phát hiện khuôn mặt: {MODEL}")
        print("Tải tệp haarcascade_frontalface_default.xml từ kho OpenCV và đặt vào thư mục models.")
        return 1
    classifier = getattr(cv2, "CascadeClassifier", None)
    if classifier is None:
        print(f"OpenCV {cv2.__version__} không có CascadeClassifier.")
        print("Cài OpenCV 4.12.0.88 trong môi trường ảo: python -m pip install opencv-python==4.12.0.88")
        return 1
    detector = classifier(str(MODEL))
    if detector.empty():
        print(f"Không đọc được tệp mô hình: {MODEL}. Hãy tải lại tệp XML gốc.")
        return 1

    camera = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not camera.isOpened():
        print(f"Không mở được camera {args.camera}. Thử --camera 1 hoặc đóng ứng dụng khác đang dùng camera.")
        camera.release()
        return 1

    print("Nhấn Q hoặc Esc trong cửa sổ video để thoát.")
    failures = 0
    last_time = time.perf_counter()
    try:
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 30:
                    print("Không đọc được hình từ webcam. Kiểm tra lại kết nối.")
                    return 1
                time.sleep(0.05)
                continue
            failures = 0
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.equalizeHist(gray)
            faces = detector.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60))
            for x, y, width, height in faces:
                cv2.rectangle(frame, (x, y), (x + width, y + height), (0, 255, 0), 2)
                cv2.putText(frame, "Face", (x, max(20, y - 8)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            now = time.perf_counter()
            fps = 1 / max(now - last_time, 1e-6)
            last_time = now
            cv2.putText(frame, f"Faces: {len(faces)} | FPS: {fps:.1f} | Q: Exit", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            cv2.imshow("Phat hien khuon mat", frame)
            if cv2.waitKey(1) & 0xFF in (27, ord("q"), ord("Q")):
                break
    finally:
        camera.release()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
