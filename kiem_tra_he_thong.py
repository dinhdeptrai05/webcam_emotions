"""Kiểm tra sẵn sàng cục bộ, không mở camera và không chỉnh sửa CSDL."""
import argparse
import hashlib
import importlib
import json
import platform
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODELS = {
    'face_detection_yunet_2023mar.onnx': '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4',
    'facial_expression_recognition_mobilefacenet_2022july.onnx': '4f61307602fc089ce20488a31d4e4614e3c9753a7d6c41578c854858b183e1a9',
}


def check_database(path):
    if not path.exists():
        return 'PASS', 'Chưa có CSDL; ứng dụng sẽ tạo khi chạy lần đầu.'
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        connection.execute('BEGIN')
        if connection.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
            return 'FAIL', 'CSDL không vượt qua kiểm tra tính toàn vẹn.'
        if connection.execute('PRAGMA foreign_key_check').fetchone() is not None:
            return 'FAIL', 'Có bản ghi không liên kết đúng với phiên.'
        required = {
            'sessions': {'session_id', 'start_time', 'end_time', 'duration_sec', 'status', 'config_json'},
            'records': {'record_id', 'session_id', 'timestamp', 'elapsed_sec', 'emotion_label', 'confidence'},
        }
        for table, columns in required.items():
            actual = {row[1] for row in connection.execute(f'PRAGMA table_info({table})')}
            if not columns <= actual:
                return 'FAIL', f'Bảng {table} thiếu các cột cần thiết.'
        active = connection.execute("SELECT COUNT(*) FROM sessions WHERE status='ACTIVE'").fetchone()[0]
        if active:
            return 'WARN', f'Có {active} phiên ACTIVE. Không sửa trạng thái trong bước kiểm tra này.'
        return 'PASS', 'CSDL hợp lệ, không có bản ghi mồ côi.'
    finally:
        connection.close()


def run_checks(root=ROOT):
    root = Path(root)
    checks = []

    def add(name, status, detail):
        checks.append({'name': name, 'status': status, 'detail': detail})

    add('python', 'PASS' if sys.version_info[:2] == (3, 13) else 'WARN',
        f'{platform.python_version()} / {platform.machine()}; bản đã kiểm thử: Python 3.13 64-bit.')
    add('platform', 'PASS' if sys.platform == 'win32' else 'FAIL',
        'Windows (backend camera DirectShow).' if sys.platform == 'win32' else 'Bản hiện tại dùng camera DirectShow, cần Windows.')
    modules = {}
    for name, expected in [('numpy', '2.2.6'), ('cv2', '4.12.0'), ('tkinter', None)]:
        try:
            module = importlib.import_module(name)
            modules[name] = module
            version = str(getattr(module, '__version__', getattr(module, 'TkVersion', '')))
            add(name, 'PASS' if expected is None or version == expected else 'WARN',
                f'Phiên bản {version}' + (f'; bản đã kiểm thử {expected}' if expected else ''))
        except Exception as exc:
            add(name, 'FAIL', f'Không nạp được thư viện: {exc}')
    valid_models = True
    for name, expected in MODELS.items():
        path = root / 'models' / name
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            valid = digest == expected
            valid_models &= valid
            add(name, 'PASS' if valid else 'FAIL', f'SHA256: {digest}')
        except OSError as exc:
            valid_models = False
            add(name, 'FAIL', f'Không đọc được mô hình: {exc.strerror or type(exc).__name__}')
    if valid_models and 'cv2' in modules and 'numpy' in modules:
        try:
            cv2, np = modules['cv2'], modules['numpy']
            detector = cv2.FaceDetectorYN.create(str(root / 'models' / next(iter(MODELS))), '', (320, 240), 0.8)
            detector.detect(np.zeros((240, 320, 3), dtype=np.uint8))
            model = cv2.dnn.readNetFromONNX(str(root / 'models' / list(MODELS)[1]))
            model.setInput(np.zeros((1, 3, 112, 112), dtype=np.float32), 'data')
            scores = model.forward('label').reshape(-1)
            if scores.size != 7 or not np.isfinite(scores).all():
                raise ValueError('Đầu ra cảm xúc không có 7 giá trị hữu hạn.')
            add('onnx_inference', 'PASS', 'Hai mô hình nạp và suy luận được với ảnh/tensor giả lập.')
        except Exception as exc:
            add('onnx_inference', 'FAIL', f'Lỗi suy luận mô hình: {exc}')
    else:
        add('onnx_inference', 'FAIL', 'Bỏ qua do mô hình hoặc thư viện chưa hợp lệ.')
    try:
        from cai_dat import load_settings
        settings = load_settings(root / 'data' / 'cai_dat.json')
        add('settings', 'PASS', settings)
    except (OSError, ValueError, ImportError) as exc:
        add('settings', 'FAIL', f'Cài đặt lỗi: {exc}')
    try:
        status, detail = check_database(root / 'data' / 'cam_xuc.sqlite3')
        add('database', status, detail)
    except (OSError, sqlite3.Error) as exc:
        add('database', 'FAIL', f'Không kiểm tra được CSDL: {exc}')
    return {
        'checked_at_utc': datetime.now(timezone.utc).isoformat(),
        'ready': not any(check['status'] == 'FAIL' for check in checks),
        'checks': checks,
        'scope': 'Không mở webcam. Không đo độ chính xác hay FPS thực tế. Không thay đổi trạng thái phiên.',
    }


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Lưu báo cáo JSON tại đường dẫn chỉ định')
    args = parser.parse_args()
    report = run_checks()
    for check in report['checks']:
        detail = check['detail']
        print(f"[{check['status']}] {check['name']}: {detail}")
    print('\n' + ('SẴN SÀNG MỞ ỨNG DỤNG' if report['ready'] else 'CẦN XỬ LÝ CÁC MỤC FAIL TRƯỚC KHI CHẠY'))
    print(report['scope'])
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        print(f'Đã lưu báo cáo: {args.output}')
    return 0 if report['ready'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
