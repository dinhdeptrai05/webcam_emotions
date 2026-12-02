"""Cấu hình cục bộ, kiểm tra giá trị và lưu JSON nguyên tử."""
import json
import math
import os
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from giao_dien import theme, window_size, enable_hidpi


CONFIG_PATH = Path(__file__).resolve().parent / 'data' / 'cai_dat.json'
DEFAULTS = {'camera': 0, 'threshold': 0.5, 'sample_interval': 0.5, 'smoothing': 0.4}
FIELDS = {
    'camera': 'Chỉ số camera (số nguyên ≥ 0)',
    'threshold': 'Ngưỡng tin cậy (0–1)',
    'sample_interval': 'Khoảng lấy mẫu (giây, > 0)',
    'smoothing': 'Thời gian làm mượt (giây, ≥ 0)',
}


def validate(values):
    result = {}
    for key in DEFAULTS:
        try:
            value = values[key]
            if isinstance(value, bool):
                raise ValueError()
            number = float(value)
            if not math.isfinite(number):
                raise ValueError()
            if key == 'camera':
                if number < 0 or not number.is_integer():
                    raise ValueError()
                result[key] = int(number)
            else:
                if (key == 'threshold' and not 0 <= number <= 1
                        or key == 'sample_interval' and number <= 0
                        or key == 'smoothing' and number < 0):
                    raise ValueError()
                result[key] = number
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError(f'Giá trị không hợp lệ: {FIELDS[key]}') from None
    return result


def load_settings(path=CONFIG_PATH):
    path = Path(path)
    if not path.exists():
        return DEFAULTS.copy()
    with path.open(encoding='utf-8') as stream:
        values = json.load(stream)
    if not isinstance(values, dict):
        raise ValueError('Tệp cài đặt phải chứa một đối tượng JSON.')
    return validate({**DEFAULTS, **values})


def save_settings(values, path=CONFIG_PATH):
    values = validate(values)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            json.dump(values, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
    return values


class SettingsWatcher:
    """Đọc lại khi file đổi; cấu hình lỗi không thay thế cấu hình đang dùng."""
    def __init__(self, applied, overrides=None, path=CONFIG_PATH):
        self.applied = dict(applied)
        self.overrides = overrides or {}
        self.path = Path(path)
        self.signature = None
        self.next_check = 0.0

    def poll(self, now=None):
        now = time.monotonic() if now is None else now
        if now < self.next_check:
            return None
        self.next_check = now + 0.5
        stat = self.path.stat() if self.path.exists() else None
        signature = (stat.st_mtime_ns, stat.st_size) if stat else ('missing',)
        if signature == self.signature:
            return None
        self.signature = signature
        settings = validate({**load_settings(self.path), **self.overrides})
        return settings if settings != self.applied else None

    def applied_successfully(self, settings):
        self.applied = dict(settings)


class SettingsWindow:
    def __init__(self, root, path=CONFIG_PATH):
        self.root, self.path = root, path
        root.title('Cài đặt nhận diện cảm xúc')
        theme(root)
        window_size(root, 660, 480, (620, 450))
        frame = ttk.Frame(root, padding=28)
        frame.pack(fill='both', expand=True)
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text='Cài đặt hệ thống', font=('Segoe UI', 18, 'bold')).grid(
            row=0, column=0, columnspan=2, sticky='w', pady=(0, 16))
        self.variables = {}
        for row, (key, title) in enumerate(FIELDS.items(), 1):
            ttk.Label(frame, text=title).grid(row=row, column=0, sticky='w', pady=9)
            variable = tk.StringVar()
            self.variables[key] = variable
            ttk.Entry(frame, textvariable=variable, width=15).grid(
                row=row, column=1, sticky='ew', padx=(16, 0))
        ttk.Label(frame, text='Camera laptop thường là 0. Làm mượt bằng 0 để tắt.\n'
                  'Lưu để áp dụng trong khoảng 0,5 giây khi camera đang chạy.\n'
                  'Tham số dòng lệnh được ưu tiên hơn cài đặt đã lưu.',
                  wraplength=510).grid(row=5, column=0, columnspan=2, sticky='w', pady=14)
        buttons = ttk.Frame(frame)
        buttons.grid(row=6, column=0, columnspan=2, sticky='e')
        ttk.Button(buttons, text='Khôi phục mặc định', command=lambda: self.fill(DEFAULTS)).pack(side='left', padx=5)
        ttk.Button(buttons, text='Lưu cài đặt', style='Accent.TButton', command=self.save).pack(side='left', padx=5)
        ttk.Button(buttons, text='Đóng', command=root.destroy).pack(side='left')
        try:
            self.fill(load_settings(path))
        except (OSError, ValueError) as exc:
            self.fill(DEFAULTS)
            messagebox.showwarning('Không đọc được cài đặt', f'{exc}\nĐang hiển thị giá trị mặc định.', parent=root)

    def fill(self, values):
        for key, variable in self.variables.items():
            variable.set(str(values[key]))

    def save(self):
        try:
            values = save_settings({key: variable.get() for key, variable in self.variables.items()}, self.path)
        except (OSError, ValueError) as exc:
            messagebox.showerror('Không lưu được cài đặt', str(exc), parent=self.root)
            return
        self.fill(values)
        messagebox.showinfo('Đã lưu', 'Camera đang chạy sẽ tự áp dụng cấu hình.\n'
                            'Đổi camera sẽ kết thúc phiên cũ; hãy bắt đầu phiên mới.\n'
                            'Tham số dòng lệnh vẫn được ưu tiên nếu có.', parent=self.root)


def main():
    enable_hidpi()
    root = tk.Tk()
    SettingsWindow(root)
    root.mainloop()


if __name__ == '__main__':
    main()
