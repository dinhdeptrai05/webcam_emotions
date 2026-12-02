"""Xem lịch sử và xóa phiên đã đóng sau xác nhận; không chiếm camera."""
import argparse
import json
import sqlite3
import tkinter as tk
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tkinter import messagebox, ttk
from do_hieu_nang import describe_performance
from giao_dien import theme, window_size, enable_hidpi


LABELS = ('Angry', 'Disgust', 'Fear', 'Happy', 'Neutral', 'Sad', 'Surprise')
COLORS = ('#ff0000', '#00b400', '#b400b4', '#dddd00', '#999999', '#0050ff', '#ff8c00')
LOCAL_TZ = timezone(timedelta(hours=7))
STATUSES = {'Tất cả': '', 'Hoàn tất': 'COMPLETED', 'Đang chạy': 'ACTIVE',
            'Thiếu dữ liệu': 'INSUFFICIENT', 'Lỗi / gián đoạn': 'ERROR'}


def local_time(value):
    return datetime.fromisoformat(value).astimezone(LOCAL_TZ).strftime('%Y-%m-%d %H:%M:%S')


class HistoryRepository:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        connection = sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro', uri=True)
        connection.row_factory = sqlite3.Row
        return connection

    def sessions(self, status='', date=''):
        if date:
            datetime.strptime(date, '%Y-%m-%d')
        if not self.path.exists():
            return []
        connection = self.connect()
        try:
            rows = connection.execute(
                'SELECT s.*, (SELECT COUNT(*) FROM records r '
                'WHERE r.session_id=s.session_id) AS sample_count '
                'FROM sessions s ORDER BY start_time DESC'
            ).fetchall()
            return [dict(row) for row in rows
                    if (not status or row['status'] == status)
                    and (not date or local_time(row['start_time']).startswith(date))]
        finally:
            connection.close()

    def delete_session(self, session_id):
        # Khóa ghi trước khi kiểm tra trạng thái để tránh đua với tiến trình camera.
        connection = sqlite3.connect(self.path.resolve().as_uri() + '?mode=rw', uri=True)
        try:
            connection.execute('PRAGMA foreign_keys=ON')
            with connection:
                connection.execute('BEGIN IMMEDIATE')
                row = connection.execute('SELECT status FROM sessions WHERE session_id=?',
                                         (session_id,)).fetchone()
                if row is None:
                    return False
                if row[0] == 'ACTIVE':
                    raise ValueError('Phiên đang chạy. Hãy kết thúc phiên trong cửa sổ camera trước.')
                connection.execute('DELETE FROM records WHERE session_id=?', (session_id,))
                connection.execute('DELETE FROM sessions WHERE session_id=?', (session_id,))
            return True
        finally:
            connection.close()

    def detail(self, session_id):
        connection = self.connect()
        try:
            # Snapshot nhất quán nếu tiến trình nhận diện vẫn đang ghi.
            connection.execute('BEGIN')
            row = connection.execute('SELECT * FROM sessions WHERE session_id=?',
                                     (session_id,)).fetchone()
            if row is None:
                return None
            session = dict(row)
            records = [dict(row) for row in connection.execute(
                'SELECT * FROM records WHERE session_id=? '
                'ORDER BY elapsed_sec, record_id', (session_id,))]
        finally:
            connection.close()
        config = json.loads(session['config_json'])
        weights = {label: 0.0 for label in LABELS}
        for record in records:
            weights[record['emotion_label']] += record['confidence']
        total = sum(weights.values())
        percentages = {label: value / total * 100 if total else 0
                       for label, value in weights.items()}
        enough = len(records) >= config.get('min_samples', 5)
        highest = max(weights.values())
        winners = [label for label, value in weights.items()
                   if highest > 0 and abs(highest - value) < 1e-9]
        dominant = ('Không đủ dữ liệu' if not enough else
                    winners[0] if len(winners) == 1 else 'Hòa điểm')
        return session, records, config, percentages, dominant


class HistoryWindow:
    def __init__(self, root, path):
        self.root = root
        self.repository = HistoryRepository(path)
        self.selected = None
        root.title('Lịch sử phân tích cảm xúc')
        theme(root)
        window_size(root, 1180, 850, (1000, 760))
        outer = ttk.Frame(root, padding=24)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='Lịch sử và kết quả phân tích',
                  font=('Segoe UI', 19, 'bold')).pack(anchor='w')
        ttk.Label(outer, text='Thời gian Việt Nam (UTC+7) • Nhấn Làm mới để cập nhật dữ liệu đang ghi.',
                  ).pack(anchor='w', pady=(4, 12))
        filters = ttk.Frame(outer)
        filters.pack(fill='x')
        ttk.Label(filters, text='Trạng thái').pack(side='left')
        self.status = tk.StringVar(value='Tất cả')
        ttk.Combobox(filters, textvariable=self.status, values=list(STATUSES),
                     state='readonly', width=21).pack(side='left', padx=8)
        ttk.Label(filters, text='Ngày (YYYY-MM-DD)').pack(side='left')
        self.date = tk.StringVar()
        ttk.Entry(filters, textvariable=self.date, width=14).pack(side='left', padx=8)
        ttk.Button(filters, text='Lọc / Làm mới', style='Accent.TButton', command=self.refresh).pack(side='left')
        ttk.Button(filters, text='Bỏ lọc', command=self.clear_filters).pack(side='left', padx=8)
        table_frame = ttk.Frame(outer)
        table_frame.pack(fill='x', pady=12)
        self.table = ttk.Treeview(table_frame, columns=('time', 'status', 'duration', 'count'),
                                  show='headings', height=6, selectmode='browse')
        for name, title, width in [('time', 'Bắt đầu', 280), ('status', 'Trạng thái', 190),
                                    ('duration', 'Thời lượng (giây)', 170), ('count', 'Số mẫu', 100)]:
            self.table.heading(name, text=title)
            self.table.column(name, width=width)
        scroll = ttk.Scrollbar(table_frame, orient='vertical', command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        self.table.pack(side='left', fill='x', expand=True)
        scroll.pack(side='right', fill='y')
        self.table.bind('<<TreeviewSelect>>', self.select)
        self.summary = ttk.Label(outer, text='Chọn một phiên để xem kết quả.',
                                 font=('Segoe UI', 11), wraplength=1080)
        self.summary.pack(anchor='w', pady=(0, 10))
        actions = ttk.Frame(outer)
        actions.pack(fill='x', pady=(0, 8))
        ttk.Button(actions, text='Xóa phiên đã chọn…', style='Danger.TButton', command=self.delete_selected).pack(side='left')
        ttk.Button(actions, text='Cài đặt…', command=self.open_settings).pack(side='left', padx=8)
        tabs = ttk.Notebook(outer)
        tabs.pack(fill='both', expand=True)
        bars_tab, timeline_tab, config_tab = (ttk.Frame(tabs) for _ in range(3))
        tabs.add(bars_tab, text='Tỷ lệ cảm xúc')
        tabs.add(timeline_tab, text='Diễn biến theo thời gian')
        tabs.add(config_tab, text='Cấu hình phiên')
        performance_tab = ttk.Frame(tabs)
        tabs.add(performance_tab, text='Hiệu năng')
        self.performance = tk.Text(performance_tab, wrap='word', font=('Segoe UI', 11), state='disabled')
        performance_scroll = ttk.Scrollbar(performance_tab, command=self.performance.yview)
        self.performance.configure(yscrollcommand=performance_scroll.set)
        performance_scroll.pack(side='right', fill='y')
        self.performance.pack(fill='both', expand=True)
        self.bars = tk.Canvas(bars_tab, background='white', highlightthickness=0)
        self.bars.pack(fill='both', expand=True)
        ttk.Label(timeline_tab, text='Mỗi chấm là một mẫu hợp lệ; khoảng trống không phải Neutral. '
                  'Cuộn ngang để xem phiên dài.', wraplength=1000).pack(anchor='w', padx=10, pady=8)
        self.timeline = tk.Canvas(timeline_tab, background='white', highlightthickness=0)
        self.timeline.pack(fill='both', expand=True)
        timeline_scroll = ttk.Scrollbar(timeline_tab, orient='horizontal', command=self.timeline.xview)
        timeline_scroll.pack(fill='x')
        self.timeline.configure(xscrollcommand=timeline_scroll.set)
        self.config = tk.Text(config_tab, wrap='word', font=('Consolas', 11), state='disabled')
        self.config.pack(fill='both', expand=True)
        self.message = ttk.Label(outer, text='')
        self.message.pack(anchor='w', pady=5)
        ttk.Label(outer, text='Tỷ lệ tính theo trọng số confidence. Kết quả mang tính tham khảo, '
                  'không phải chẩn đoán.').pack(anchor='w')
        self.refresh()

    def open_settings(self):
        from cai_dat import SettingsWindow
        SettingsWindow(tk.Toplevel(self.root))

    def delete_selected(self):
        if not self.selected:
            messagebox.showinfo('Chưa chọn phiên', 'Chọn một phiên trong danh sách.', parent=self.root)
            return
        session_id = self.selected
        try:
            detail = self.repository.detail(session_id)
            if detail is None:
                self.refresh()
                return
            session, records, *_ = detail
            if session['status'] == 'ACTIVE':
                raise ValueError('Không thể xóa phiên đang chạy. Hãy kết thúc phiên trước.')
            if not messagebox.askyesno('Xác nhận xóa phiên',
                    f"Xóa phiên bắt đầu {local_time(session['start_time'])}?\n"
                    f"ID: {session_id}\n{len(records)} bản ghi cảm xúc sẽ bị xóa.\n"
                    'Thao tác không thể hoàn tác.', parent=self.root, default='no'):
                return
            deleted = self.repository.delete_session(session_id)
            self.refresh()
            self.message.configure(text='Đã xóa phiên và toàn bộ bản ghi liên quan.'
                                   if deleted else 'Phiên không còn tồn tại. Đã làm mới danh sách.')
        except (sqlite3.Error, OSError, ValueError) as exc:
            messagebox.showerror('Không xóa được phiên', str(exc), parent=self.root)

    def clear_filters(self):
        self.date.set('')
        self.status.set('Tất cả')
        self.refresh()

    def clear_detail(self):
        self.selected = None
        self.bars.delete('all')
        self.timeline.delete('all')
        self.config.configure(state='normal')
        self.config.delete('1.0', 'end')
        self.config.configure(state='disabled')
        self.summary.configure(text='Chọn một phiên để xem kết quả.')
        self.performance.configure(state='normal')
        self.performance.delete('1.0', 'end')
        self.performance.configure(state='disabled')

    def refresh(self):
        try:
            rows = self.repository.sessions(STATUSES[self.status.get()], self.date.get().strip())
        except ValueError:
            messagebox.showerror('Ngày không hợp lệ', 'Nhập ngày theo dạng YYYY-MM-DD, ví dụ 2026-11-27.')
            return
        except (sqlite3.Error, OSError) as exc:
            messagebox.showerror('Không tải được lịch sử', str(exc))
            return
        previous = self.selected
        self.table.delete(*self.table.get_children())
        self.clear_detail()
        for row in rows:
            status = next((label for label, code in STATUSES.items() if code == row['status']), row['status'])
            duration = f"{row['duration_sec']:.1f}" if row['duration_sec'] is not None else '—'
            self.table.insert('', 'end', iid=row['session_id'], values=(
                local_time(row['start_time']), status, duration, row['sample_count']))
        self.message.configure(text=f'{len(rows)} phiên' if rows else 'Chưa có phiên phù hợp. Nhấn S trong cửa sổ camera để ghi phiên mới.')
        if rows:
            self.table.selection_set(previous if previous and self.table.exists(previous)
                                     else rows[0]['session_id'])
            self.select()

    def select(self, event=None):
        selection = self.table.selection()
        if not selection:
            return
        self.selected = selection[0]
        try:
            detail = self.repository.detail(self.selected)
        except (sqlite3.Error, OSError, ValueError, KeyError) as exc:
            self.clear_detail()
            messagebox.showerror('Không tải được chi tiết', str(exc))
            return
        if detail is None:
            self.clear_detail()
            return
        session, records, config, percentages, dominant = detail
        self.summary.configure(text=f"Phiên {session['session_id']}\n"
                               f"{len(records)} mẫu hợp lệ • Cảm xúc chủ đạo: {dominant}"
                               + (' • Phiên đang chạy: số liệu tạm thời' if session['status'] == 'ACTIVE' else ''))
        self.bars.delete('all')
        for i, (label, color) in enumerate(zip(LABELS, COLORS)):
            y = 30 + i * 38
            self.bars.create_text(20, y, text=label, anchor='w', font=('Segoe UI', 11))
            self.bars.create_rectangle(120, y - 10, 620, y + 10, fill='#f0f0f0', outline='')
            if percentages[label]:
                self.bars.create_rectangle(120, y - 10, 120 + 5 * percentages[label], y + 10,
                                           fill=color, outline='')
            self.bars.create_text(640, y, text=f'{percentages[label]:.1f}%', anchor='w')
        self.draw_timeline(session, records)
        self.config.configure(state='normal')
        self.config.delete('1.0', 'end')
        self.config.insert('1.0', json.dumps(config, ensure_ascii=False, indent=2))
        self.config.configure(state='disabled')

        self.performance.configure(state='normal')
        self.performance.delete('1.0', 'end')
        self.performance.insert('1.0', describe_performance(config.get('performance')))
        self.performance.configure(state='disabled')

    def draw_timeline(self, session, records):
        canvas = self.timeline
        canvas.delete('all')
        duration = max(session['duration_sec'] or 0,
                       max((record['elapsed_sec'] for record in records), default=0), 1)
        width = max(950, int(duration * 12) + 180)
        canvas.configure(scrollregion=(0, 0, width, 310))
        canvas.xview_moveto(0)
        scale = (width - 180) / duration
        for i, label in enumerate(LABELS):
            y = 25 + i * 32
            canvas.create_text(10, y, text=label, anchor='w')
            canvas.create_line(100, y, width - 50, y, fill='#eeeeee')
        step = max(1, int(duration / 10))
        for seconds in range(0, int(duration) + 1, step):
            x = 100 + seconds * scale
            canvas.create_text(x, 265, text=f'{seconds}s')
        for record in records:
            index = LABELS.index(record['emotion_label'])
            x, y = 100 + record['elapsed_sec'] * scale, 25 + index * 32
            dot = canvas.create_oval(x - 3, y - 3, x + 3, y + 3,
                                     fill=COLORS[index], outline='')
            tip = (f"{record['elapsed_sec']:.2f}s | {record['emotion_label']} | "
                   f"confidence {record['confidence']:.1%} | ID {record.get('face_id') or '—'}")
            canvas.tag_bind(dot, '<Enter>', lambda event, text=tip: self.message.configure(text=text))
        if not records:
            canvas.create_text(350, 290, text='Không có mẫu hợp lệ trong phiên này.')


def main():
    enable_hidpi()
    parser = argparse.ArgumentParser()
    parser.add_argument('--database', type=Path,
                        default=Path(__file__).resolve().parent / 'data' / 'cam_xuc.sqlite3')
    args = parser.parse_args()
    root = tk.Tk()
    HistoryWindow(root, args.database)
    root.mainloop()


if __name__ == '__main__':
    main()
