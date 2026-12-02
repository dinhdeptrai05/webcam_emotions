import argparse
import platform
import queue
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from quan_ly_phien import SessionStore, print_summary
from theo_doi_cam_xuc import FaceTracker
from cai_dat import load_settings, validate, SettingsWatcher
from xu_ly_realtime import RealtimePipeline
from do_hieu_nang import PerformanceMeter
from dieu_khien import command_queue, emit_event
from khoa_ung_dung import SingleInstance, AlreadyRunningError
from giao_dien import enable_hidpi
from video_ui import compose_video, video_bounds


MODEL_DIR = Path(__file__).resolve().parent / "models"

# Thứ tự nhãn đúng theo mô hình OpenCV Zoo
LABELS = [
    "Angry", "Disgust", "Fear", "Happy",
    "Neutral", "Sad", "Surprise"
]

# Màu BGR riêng cho từng cảm xúc khi vẽ bằng OpenCV
EMOTION_COLORS = {
    "Angry": (0, 0, 255),        # Đỏ
    "Disgust": (0, 180, 0),      # Xanh lá
    "Fear": (180, 0, 180),       # Tím
    "Happy": (0, 255, 255),      # Vàng
    "Neutral": (180, 180, 180),  # Xám
    "Sad": (255, 80, 0),         # Xanh dương
    "Surprise": (0, 140, 255),   # Cam
}

WINDOW_NAME = "Nhan dien cam xuc"
WINDOW_SCALE = 1.3

# Vị trí chuẩn của hai mắt, mũi và hai khóe miệng
STANDARD_POINTS = np.array([
    [38.2946, 51.6963],
    [73.5318, 51.5014],
    [56.0252, 71.7366],
    [41.5493, 92.3655],
    [70.7299, 92.2041],
], dtype=np.float32)


def predict_emotion(model, frame, face):
    landmarks = face[4:14].reshape(5, 2).astype(np.float32)

    matrix, _ = cv2.estimateAffinePartial2D(
        landmarks, STANDARD_POINTS, method=cv2.LMEDS
    )
    if matrix is None:
        return None

    aligned_face = cv2.warpAffine(frame, matrix, (112, 112))

    # Đổi BGR sang RGB, chuẩn hóa về [-1, 1]
    blob = cv2.dnn.blobFromImage(
        aligned_face,
        scalefactor=1 / 127.5,
        size=(112, 112),
        mean=(127.5, 127.5, 127.5),
        swapRB=True
    )

    model.setInput(blob, "data")
    scores = model.forward("label").reshape(-1)

    if scores.size != 7 or not np.isfinite(scores).all():
        raise ValueError("Dau ra mo hinh khong hop le.")

    # Chuyển logits thành xác suất nếu đầu ra chưa chuẩn hóa
    if np.any(scores < 0) or not np.isclose(scores.sum(), 1, atol=0.001):
        scores = np.exp(scores - scores.max())
        scores /= scores.sum()

    return scores


def run_app():
    enable_hidpi()
    parser = argparse.ArgumentParser()
    parser.add_argument("--camera", type=int)
    parser.add_argument("--threshold", type=float)
    parser.add_argument("--sample-interval", type=float)
    parser.add_argument("--history", action="store_true")
    parser.add_argument('--history-gui', action='store_true', help='Mo cua so lich su')
    parser.add_argument('--settings', action='store_true', help='Mo cua so cai dat')
    parser.add_argument('--controlled', action='store_true', help=argparse.SUPPRESS)
    parser.add_argument('--smoothing', type=float,
                        help='Thoi gian lam muot (giay), 0 de tat')
    args = parser.parse_args()
    commands = command_queue(sys.stdin) if args.controlled else None
    if args.settings:
        from cai_dat import main as settings_main
        settings_main()
        return
    if args.history_gui:
        from lich_su_phien import main as history_main
        # Giao diện có parser riêng, không truyền các cờ nhận diện sang.
        sys.argv = [sys.argv[0]]
        history_main()
        return
    try:
        overrides = {key: getattr(args, key) for key in
                     ('camera', 'threshold', 'sample_interval', 'smoothing')
                     if getattr(args, key) is not None}
        settings = load_settings()
        settings.update(overrides)
        for key, value in validate(settings).items():
            setattr(args, key, value)
    except (OSError, ValueError) as exc:
        parser.error(f'{exc}. Mo --settings de sua hoac khoi phuc mac dinh.')

    data_dir = Path(__file__).resolve().parent / 'data'
    data_dir.mkdir(exist_ok=True)
    try:
        store = SessionStore(
            data_dir / 'cam_xuc.sqlite3', LABELS,
            args.threshold, args.sample_interval,
            recover=not args.history,
        )
    except (sqlite3.Error, OSError) as exc:
        print(f'Khong mo duoc du lieu phien: {exc}')
        return
    if args.history:
        try:
            history = store.history()
            if not history:
                print('Chua co phien phan tich.')
            for session_id, started, status, duration in history:
                print(f'\n{started} | {status} | {(duration or 0):.1f}s')
                result = store.summary(session_id)
                result.update(session_id=session_id, status=status)
                print_summary(result)
        finally:
            store.close()
        return

    face_path = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
    emotion_path = (
        MODEL_DIR /
        "facial_expression_recognition_mobilefacenet_2022july.onnx"
    )

    for path in (face_path, emotion_path):
        if not path.is_file():
            print(f"Thieu mo hinh: {path}")
            store.close()
            return

    pipeline = None
    failed = False
    meter = None
    try:
        def analyzer_factory():
            detector = cv2.FaceDetectorYN.create(str(face_path), '', (640, 480), 0.8)
            emotion_model = cv2.dnn.readNetFromONNX(str(emotion_path))

            def analyze(frame):
                height, width = frame.shape[:2]
                detector.setInputSize((width, height))
                _, faces = detector.detect(frame)
                detections = []
                if faces is not None:
                    for face in faces:
                        prediction = predict_emotion(emotion_model, frame, face)
                        if prediction is not None:
                            detections.append((face, prediction))
                return detections
            return analyze

        pipeline = RealtimePipeline(
            lambda index=args.camera: cv2.VideoCapture(index, cv2.CAP_DSHOW), analyzer_factory)
        pipeline.start()

        print('S: bat dau | E: ket thuc | H: lich su | K: cai dat | Q/Esc: thoat')
        print('Thong ke khoa vao ID mat chinh. Mat ID: ket thuc va tao phien moi.')
        cv2.namedWindow(
            WINDOW_NAME, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO
        )
        window_resized = False
        display_bounds = video_bounds()
        last_frame_time = time.monotonic()
        last_result = None
        tracker = FaceTracker(smoothing=args.smoothing)
        output_version = 0
        current_output = None
        results = []
        session_boundary = time.monotonic()
        info = None
        summary_at = 0.0
        last_ai_at = time.monotonic()
        ai_fps = 0.0
        startup_at = time.monotonic()
        camera_ready = False
        last_camera_state = None
        watcher = SettingsWatcher(settings, overrides)

        while True:
            try:
                changed = watcher.poll()
            except (OSError, ValueError) as exc:
                print(f'Khong ap dung cai dat moi, giu cau hinh cu: {exc}', flush=True)
                emit_event(args.controlled, 'settings_error')
                changed = None
            if changed is not None:
                camera_changed = changed['camera'] != args.camera
                if camera_changed:
                    result = store.finish(performance=meter.snapshot(time.monotonic())
                                          if meter is not None and store.session_id else None)
                    if result:
                        last_result = result
                        print_summary(result)
                        emit_event(args.controlled, 'ended', session_id=result['session_id'],
                                   count=result['count'], dominant=result['dominant'], status=result['status'])
                    meter = None
                    if not pipeline.close():
                        raise ValueError('Camera cu chua dung; khong mo camera moi de tranh xung dot.')
                    pipeline = RealtimePipeline(
                        lambda index=changed['camera']: cv2.VideoCapture(index, cv2.CAP_DSHOW),
                        analyzer_factory)
                    pipeline.start()
                    output_version = 0
                    tracker.reset()
                    camera_ready = False
                    last_camera_state = None
                    startup_at = time.monotonic()
                    window_resized = False
                store.apply_settings(changed['threshold'], changed['sample_interval'], changed['smoothing'])
                tracker.set_smoothing(changed['smoothing'])
                for name, value in changed.items():
                    setattr(args, name, value)
                watcher.applied_successfully(changed)
                session_boundary = time.monotonic()
                current_output = None
                results = []
                info = None
                summary_at = 0
                emit_event(args.controlled, 'settings_applied', camera_changed=camera_changed)
            if pipeline.error:
                print(pipeline.error)
                failed = True
                break
            _, live = pipeline.frames.read()
            camera_state = getattr(pipeline, 'camera_state', 'ready')
            if camera_state != last_camera_state:
                emit_event(args.controlled, 'camera_state', state=camera_state)
                last_camera_state = camera_state
            if time.monotonic() - getattr(pipeline, 'last_capture_progress', time.monotonic()) > 10:
                raise ValueError('Driver camera khong phan hoi trong 10 giay.')
            output_version, output = pipeline.outputs.read(output_version)
            if output is not None:
                if meter is not None and store.session_id is not None:
                    meter.output(output, time.monotonic())
                current_output = output
                if output.source.captured_at > session_boundary:
                    results = tracker.update(output.detections, output.source.captured_at)
                    # Chỉ lấy mẫu một lần cho một đầu ra mới, không lấy lại kết quả cũ.
                    if camera_state == 'ready' and time.monotonic() - output.source.captured_at <= 0.5:
                        for _, face_id, index, confidence, raw_confidence in results:
                            if face_id == tracker.primary_id and raw_confidence >= args.threshold:
                                store.sample(LABELS[index], confidence, face_id=face_id)
                now_ai = time.monotonic()
                ai_fps = 1 / max(now_ai - last_ai_at, 1e-6)
                last_ai_at = now_ai
            if live is None:
                frame = np.zeros((480, 640, 3), dtype=np.uint8)
                cv2.putText(frame, 'Opening camera...', (30, 80),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
                if time.monotonic() - startup_at > 10:
                    raise ValueError('Camera khong tra frame trong 10 giay.')
            else:
                if not camera_ready:
                    camera_ready = True
                    emit_event(args.controlled, 'ready')
                if camera_state == 'ready' and time.monotonic() - live.captured_at > 3:
                    raise ValueError('Camera khong tra frame moi trong 3 giay.')
                # Luôn hiển thị frame mới; vẽ lên bản sao để không sửa ảnh worker đang đọc.
                frame = live.frame.copy()

            age = (time.monotonic() - current_output.source.captured_at
                   if current_output is not None else float('inf'))
            displayed_packet = live
            # Một khung camera chính: dùng đúng ảnh AI đã phân tích để box/nhãn khớp mặt.
            # Khi AI quá chậm, trở về video trực tiếp và ẩn kết quả đã cũ.
            if current_output is not None and age <= 0.5 and camera_state == 'ready':
                frame = current_output.source.frame.copy()
                displayed_packet = current_output.source
            height, width = frame.shape[:2]
            fresh_results = results if age <= 0.5 and camera_state == 'ready' else []
            for face, face_id, index, confidence, raw_confidence in fresh_results:
                label = LABELS[index]
                x, y, w, h = face[:4].astype(int)
                color = EMOTION_COLORS[label]

                if confidence >= args.threshold and raw_confidence >= args.threshold:
                    text = f"ID {face_id} {label}: {confidence:.0%}"
                else:
                    text = f"ID {face_id} Uncertain: {confidence:.0%}"

                cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
                cv2.putText(
                    frame, text, (max(0, x), max(25, y - 10)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, color, 2
                )

            now = time.monotonic()
            fps = 1 / max(now - last_frame_time, 1e-6)
            last_frame_time = now
            active = store.session_id is not None
            if now - summary_at >= 0.5:
                info = store.summary() if active else last_result
                summary_at = now
            lines = [
                f"{'RECORDING' if active else 'READY'} | UI: {fps:.0f} FPS",
                'S: Start | E: End | H: History | K: Settings',
                f'Primary ID: {tracker.primary_id or "--"} | EMA: {args.smoothing:.1f}s',
            ]
            lines.append(f'Camera: {pipeline.capture_fps:.0f} | AI: {ai_fps:.1f} FPS')
            if camera_state == 'reconnecting':
                lines.append('Reconnecting camera - sampling paused')
            lines.append(f'AI age: {age * 1000:.0f} ms' if current_output else 'AI loading...')
            if current_output:
                lines.append(f'Inference: {current_output.processing_ms:.0f} ms')
            if age > 0.5 and current_output:
                lines.append('AI stale - sampling paused')
            if active:
                lines.append(f'Time: {now - store.started:.1f}s')
            if not fresh_results:
                lines.append('No face - no sample recorded')
            elif not any(item[1] == tracker.primary_id for item in results):
                lines.append('Primary lost: E then S for new session')
            if info:
                lines.append(f"Samples: {info['count']} | " + (
                    f"Dominant: {info['dominant'] or 'Tie'}" if info['enough']
                    else 'Insufficient data (need 5 samples)'
                ))
                lines.extend(f'{label}: {value:.1f}%'
                             for label, value in info['percentages'].items())
            display = compose_video(frame, lines, EMOTION_COLORS, display_bounds)
            if not window_resized:
                cv2.resizeWindow(WINDOW_NAME, display.shape[1], display.shape[0])
                # Đợi AI khởi động để có đủ các dòng thống kê trước khi chốt kích thước.
                window_resized = current_output is not None
            cv2.imshow(WINDOW_NAME, display)
            if meter is not None and store.session_id is not None:
                meter.display(displayed_packet)

            key = cv2.waitKey(15) & 0xFF
            if commands is not None:
                try:
                    key = commands.get_nowait()
                except queue.Empty:
                    pass
            if key in (ord('s'), ord('S')):
                if store.session_id is None:
                    store.start(args.camera, smoothing=args.smoothing, runtime={
                        'os': platform.system(), 'os_release': platform.release(),
                        'architecture': platform.machine(), 'processor': platform.processor(),
                        'python': platform.python_version(), 'opencv': cv2.__version__,
                        'models': [face_path.name, emotion_path.name],
                    })
                    meter = PerformanceMeter(store.started)
                    tracker.reset()
                    results = []
                    session_boundary = time.monotonic()
                    summary_at = 0
                    last_result = None
                    emit_event(args.controlled, 'started', session_id=store.session_id)
            elif key in (ord('e'), ord('E')):
                result = store.finish(performance=meter.snapshot(time.monotonic())
                                      if meter is not None and store.session_id else None)
                if result:
                    last_result = result
                    print_summary(result)
                    summary_at = 0
                    meter = None
                    emit_event(args.controlled, 'ended', session_id=result['session_id'],
                               count=result['count'], dominant=result['dominant'], status=result['status'])
            elif key in (ord('h'), ord('H')):
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name('lich_su_phien.py'))],
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
            elif key in (ord('k'), ord('K')):
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name('cai_dat.py'))],
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                )
            elif key in (27, ord("q"), ord("Q")):
                break
            if cv2.getWindowProperty(
                WINDOW_NAME, cv2.WND_PROP_VISIBLE
            ) < 1:
                break

    except KeyboardInterrupt:
        print("Da dung chuong trinh.")
    except (cv2.error, sqlite3.Error, ValueError) as exc:
        failed = True
        print(f'Loi xu ly: {exc}')
    finally:
        try:
            result = store.finish(error=failed, performance=meter.snapshot(time.monotonic())
                                  if meter is not None and store.session_id else None)
            if result:
                print_summary(result)
        finally:
            if pipeline is not None and not pipeline.close():
                print('Driver/AI chua dung trong 2 giay; worker daemon se dong khi thoat.')
            cv2.destroyAllWindows()
            store.close()
            emit_event(args.controlled, 'stopped', error=failed)


def main():
    # Lịch sử/cài đặt không chiếm camera, vẫn được mở song song.
    if any(flag in sys.argv[1:] for flag in ('--history', '--history-gui', '--settings', '--help', '-h')):
        return run_app()
    try:
        with SingleInstance(Path(__file__).resolve().parent / 'data' / '.camera.lock'):
            return run_app()
    except (AlreadyRunningError, OSError) as exc:
        print(str(exc), flush=True)


if __name__ == "__main__":
    main()
