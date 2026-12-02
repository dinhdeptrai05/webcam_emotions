"""Kiểm tra webcam trước khi tích hợp mô hình nhận diện biểu cảm."""
import argparse
import sys
import time

import cv2


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Kiểm tra hình ảnh từ webcam")
    parser.add_argument("--camera", type=int, default=0, help="Chỉ số camera (mặc định: 0)")
    args = parser.parse_args()

    camera = cv2.VideoCapture(args.camera, cv2.CAP_DSHOW)
    if not camera.isOpened():
        print(f"Không mở được camera {args.camera}. Kiểm tra kết nối, quyền camera hoặc thử --camera 1.")
        camera.release()
        return 1

    previous = time.perf_counter()
    failures = 0
    print("Đã mở camera. Nhấn Q hoặc Esc trong cửa sổ video để thoát.")
    try:
        while True:
            ok, frame = camera.read()
            if not ok or frame is None:
                failures += 1
                if failures >= 30:
                    print("Không thể đọc hình ảnh từ camera. Hãy kiểm tra kết nối.")
                    return 1
                time.sleep(0.05)
                continue
            failures = 0
            now = time.perf_counter()
            fps = 1.0 / max(now - previous, 1e-6)
            previous = now
            cv2.putText(frame, f"Camera {args.camera} | FPS: {fps:.1f} | Q: Exit",
                        (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (0, 255, 0), 2)
            cv2.imshow("Kiem tra webcam", frame)
            if cv2.waitKey(1) & 0xFF in (27, ord("q"), ord("Q")):
                break
    finally:
        camera.release()
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
