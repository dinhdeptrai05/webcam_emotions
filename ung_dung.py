"""Cửa sổ điều khiển desktop cho nhận diện, lịch sử và cài đặt."""
import json
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

from dieu_khien import PREFIX
from giao_dien import theme, window_size, enable_hidpi, NAVY, ACCENT

ROOT = Path(__file__).resolve().parent


class MainWindow:
    def __init__(self, root):
        self.root = root
        self.process = None
        self.events = queue.Queue()
        self.ready = False
        self.recording = False
        self.pending = False
        self.closing = False
        root.title('Hệ thống nhận diện cảm xúc webcam')
        theme(root)
        window_size(root, 1080, 740, (980, 650))
        root.protocol('WM_DELETE_WINDOW', self.close)
        sidebar = tk.Frame(root, bg=NAVY, width=210)
        sidebar.pack(side='left', fill='y')
        sidebar.pack_propagate(False)
        tk.Label(sidebar, text='EMOTION\nSTUDIO', bg=NAVY, fg='white',
                 font=('Segoe UI', 21, 'bold'), justify='left').pack(anchor='w', padx=24, pady=(30, 4))
        tk.Label(sidebar, text='WEBCAM ANALYTICS', bg=NAVY, fg='#8ca7c4',
                 font=('Segoe UI', 9)).pack(anchor='w', padx=24, pady=(0, 36))
        for title, command in [('Tổng quan', lambda: None), ('Lịch sử & kết quả', self.history),
                                ('Cài đặt hệ thống', self.settings)]:
            tk.Button(sidebar, text=title, command=command, anchor='w', relief='flat',
                      bd=0, bg='#1d3c55' if title == 'Tổng quan' else NAVY,
                      fg='white', activebackground='#24475f', activeforeground='white',
                      cursor='hand2', font=('Segoe UI', 11), padx=20, pady=14).pack(fill='x', padx=12, pady=3)
        tk.Label(sidebar, text='XỬ LÝ TRÊN THIẾT BỊ\nKhông lưu ảnh / video', bg=NAVY,
                 fg='#9bb2c9', justify='left', font=('Segoe UI', 9)).pack(side='bottom', anchor='w', padx=24, pady=24)
        frame = ttk.Frame(root, padding=(28, 26))
        frame.pack(fill='both', expand=True)
        ttk.Label(frame, text='KHÔNG GIAN PHÂN TÍCH', style='Muted.TLabel').pack(anchor='w')
        ttk.Label(frame, text='Nhận diện cảm xúc', style='Title.TLabel').pack(anchor='w', pady=(4, 6))
        ttk.Label(frame, text='Quan sát biểu cảm, theo dõi diễn biến và xem lại từng phiên.',
                  style='Muted.TLabel').pack(anchor='w', pady=(0, 22))
        cards = ttk.Frame(frame)
        cards.pack(fill='x', pady=(0, 18))
        self.camera_badge = tk.StringVar(value='Chưa kết nối')
        self.session_badge = tk.StringVar(value='Chưa bắt đầu')
        for i, (title, variable) in enumerate([('CAMERA', self.camera_badge), ('PHIÊN PHÂN TÍCH', self.session_badge)]):
            cards.columnconfigure(i, weight=1)
            card = ttk.Frame(cards, style='Card.TFrame', padding=18)
            card.grid(row=0, column=i, sticky='nsew', padx=(0, 12 if i == 0 else 0))
            ttk.Label(card, text=title, style='CardMuted.TLabel').pack(anchor='w')
            ttk.Label(card, textvariable=variable, style='CardValue.TLabel').pack(anchor='w', pady=(6, 0))
        self.status = tk.StringVar(value='Camera chưa mở')
        control_card = ttk.Frame(frame, style='Card.TFrame', padding=18)
        control_card.pack(fill='x')
        ttk.Label(control_card, text='Điều khiển phiên', style='CardValue.TLabel').pack(anchor='w')
        ttk.Label(control_card, textvariable=self.status, style='CardMuted.TLabel',
                  wraplength=650).pack(anchor='w', pady=(8, 16))
        controls = ttk.Frame(control_card, style='Card.TFrame')
        controls.pack(fill='x')
        self.open_button = ttk.Button(controls, text='Mở camera', command=self.open_camera)
        self.start_button = ttk.Button(controls, text='Bắt đầu phiên', style='Accent.TButton', command=lambda: self.send('start'))
        self.end_button = ttk.Button(controls, text='Kết thúc phiên', command=lambda: self.send('end'))
        self.close_button = ttk.Button(controls, text='Đóng camera', style='Danger.TButton', command=lambda: self.send('close'))
        for button in (self.open_button, self.start_button, self.end_button, self.close_button):
            button.pack(side='left', padx=(0, 8))
        links = ttk.Frame(frame)
        links.pack(fill='x', pady=14)
        ttk.Button(links, text='Lịch sử / kết quả / hiệu năng', command=self.history).pack(side='left', padx=(0, 10))
        ttk.Button(links, text='Cài đặt', command=self.settings).pack(side='left')
        self.summary = tk.StringVar(value='Chưa có kết quả phiên trong lần mở ứng dụng này.')
        ttk.Label(frame, textvariable=self.summary, wraplength=650, style='Muted.TLabel').pack(anchor='w', pady=(0, 14))
        ttk.Label(frame, text='Nhật ký hoạt động', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.log = tk.Text(frame, height=6, wrap='word', state='disabled', font=('Consolas', 10),
                           relief='flat', borderwidth=0, padx=14, pady=12,
                           background='#e9eff5', foreground='#455b72')
        self.log.pack(fill='both', expand=True, pady=5)
        ttk.Label(frame, text='Đóng camera sẽ lưu và kết thúc phiên đang chạy.\n'
                  'Kết quả là dự đoán của mô hình, không phải chẩn đoán.', style='Muted.TLabel').pack(anchor='w', pady=(10, 0))
        self.buttons()
        root.after(100, self.poll)

    def alive(self):
        return self.process is not None and self.process.poll() is None

    def buttons(self):
        alive = self.alive()
        self.camera_badge.set('Đã kết nối' if self.ready and alive else 'Đang mở…' if alive else 'Chưa kết nối')
        self.session_badge.set('Đang ghi nhận' if self.recording else 'Sẵn sàng' if self.ready and alive else 'Chưa bắt đầu')
        for button, enabled in (
            (self.open_button, not alive and not self.closing),
            (self.start_button, alive and self.ready and not self.recording and not self.pending and not self.closing),
            (self.end_button, alive and self.recording and not self.pending and not self.closing),
            (self.close_button, alive and not self.closing),
        ):
            button.configure(state='normal' if enabled else 'disabled')

    def append(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', text.rstrip() + '\n')
        if int(self.log.index('end-1c').split('.')[0]) > 300:
            self.log.delete('1.0', '50.0')
        self.log.see('end')
        self.log.configure(state='disabled')

    def open_camera(self):
        if self.alive():
            return
        self.ready = self.recording = self.pending = False
        self.status.set('Đang mở camera…')
        try:
            # Cửa sổ chính có thể chạy bằng pythonw; worker cần python.exe để giữ kênh stdin/stdout.
            runtime = Path(sys.executable)
            if runtime.name.lower() == 'pythonw.exe':
                runtime = runtime.with_name('python.exe')
            self.process = subprocess.Popen(
                [str(runtime), '-u', str(ROOT / 'nhan_dien_cam_xuc.py'), '--controlled'],
                cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                env=self.child_environment(),
            )
        except OSError as exc:
            self.status.set('Không mở được camera')
            messagebox.showerror('Lỗi khởi động', str(exc), parent=self.root)
            return
        threading.Thread(target=self.read_output, args=(self.process,), daemon=True).start()
        self.buttons()

    @staticmethod
    def child_environment():
        import os
        return {**os.environ, 'PYTHONIOENCODING': 'utf-8'}

    def read_output(self, process):
        try:
            for line in process.stdout:
                self.events.put((process, line))
        finally:
            process.stdout.close()

    def send(self, command):
        if not self.alive():
            return
        try:
            self.process.stdin.write(command + '\n')
            self.process.stdin.flush()
            self.pending = True
            self.status.set({'start': 'Đang bắt đầu phiên…', 'end': 'Đang lưu kết quả…',
                             'close': 'Đang kết thúc phiên và đóng camera…'}[command])
        except (OSError, ValueError):
            self.status.set('Tiến trình camera đã ngắt kết nối.')
        self.buttons()

    def poll(self):
        while not self.events.empty():
            process, line = self.events.get_nowait()
            if process is not self.process:
                continue
            if not line.startswith(PREFIX):
                self.append(line)
                continue
            try:
                event = json.loads(line[len(PREFIX):])
            except ValueError:
                self.append(line)
                continue
            name = event.get('event')
            if name == 'settings_applied':
                if event.get('camera_changed'):
                    self.ready = self.recording = self.pending = False
                    self.status.set('Đã kết thúc phiên cũ; đang chuyển camera…')
                else:
                    self.status.set('Đã áp dụng cài đặt mới — phiên đang tiếp tục'
                                    if self.recording else 'Đã áp dụng cài đặt mới')
            elif name == 'settings_error':
                self.append('Cài đặt mới không hợp lệ; camera tiếp tục dùng cấu hình cũ.')
            elif name == 'camera_state':
                self.ready = event['state'] == 'ready'
                if event['state'] == 'reconnecting':
                    self.status.set('Camera bị ngắt — đang thử kết nối lại, tạm ngừng lấy mẫu…')
                elif event['state'] == 'ready' and not self.pending and not self.closing:
                    self.status.set('Camera đã kết nối — phiên đang chạy' if self.recording
                                    else 'Camera sẵn sàng — nhấn Bắt đầu phiên')
            elif name == 'ready':
                self.ready = True
                if not self.closing and not self.pending:
                    self.status.set('Camera sẵn sàng — nhấn Bắt đầu phiên')
            elif name == 'started':
                self.recording = True
                self.pending = False
                self.status.set('Đang phân tích và ghi nhận phiên')
            elif name == 'ended':
                self.recording = self.pending = False
                self.status.set('Phiên đã lưu — có thể bắt đầu phiên mới')
                self.summary.set(f"Phiên vừa kết thúc: {event['count']} mẫu • "
                                 f"Cảm xúc chủ đạo: {event.get('dominant') or 'Hòa điểm / chưa đủ dữ liệu'}")
            elif name == 'stopped':
                self.status.set('Camera gặp lỗi — xem thông tin hoạt động bên dưới.'
                                if event.get('error') else 'Camera đã đóng, phiên đang chạy đã kết thúc.')
        if self.process is not None and not self.alive():
            if self.ready is False or self.process.returncode:
                self.status.set('Camera đã dừng — xem thông tin hoạt động để biết nguyên nhân.')
            if self.process.stdin:
                try:
                    self.process.stdin.close()
                except OSError:
                    pass
            self.process = None
            self.ready = self.recording = self.pending = False
        if self.closing and not self.alive():
            self.root.destroy()
            return
        self.buttons()
        self.root.after(100, self.poll)

    def history(self):
        from lich_su_phien import HistoryWindow
        HistoryWindow(tk.Toplevel(self.root), ROOT / 'data' / 'cam_xuc.sqlite3')

    def settings(self):
        from cai_dat import SettingsWindow
        SettingsWindow(tk.Toplevel(self.root))

    def close(self):
        self.closing = True
        if self.alive():
            self.send('close')
        else:
            self.root.destroy()


def main():
    enable_hidpi()
    root = tk.Tk()
    MainWindow(root)
    root.mainloop()


if __name__ == '__main__':
    main()
