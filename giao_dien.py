"""Bảng màu và kiểu chữ chung cho các cửa sổ desktop."""
import sys
from tkinter import ttk

BG = '#f3f6fa'
INK = '#14243b'
MUTED = '#64748b'
ACCENT = '#087f8c'
NAVY = '#12243a'


def enable_hidpi():
    if sys.platform == 'win32':
        import ctypes
        try:
            # Gọi trước khi tạo cửa sổ để Windows không phóng bitmap làm mờ chữ.
            ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (AttributeError, OSError):
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass


def theme(root):
    root.configure(background=BG)
    root.option_add('*Text.background', '#ffffff')
    root.option_add('*Text.foreground', INK)
    root.option_add('*Text.selectBackground', '#cce9ed')
    style = ttk.Style(root)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    style.configure('.', font=('Segoe UI', 10), foreground=INK, background=BG)
    style.configure('TFrame', background=BG)
    style.configure('TLabel', background=BG, foreground=INK)
    style.configure('Muted.TLabel', foreground=MUTED)
    style.configure('Title.TLabel', font=('Segoe UI', 23, 'bold'))
    style.configure('Card.TFrame', background='white')
    style.configure('Card.TLabel', background='white')
    style.configure('CardMuted.TLabel', background='white', foreground=MUTED)
    style.configure('CardValue.TLabel', background='white', font=('Segoe UI', 15, 'bold'))
    style.configure('TButton', padding=(15, 10), background='white', borderwidth=1,
                    bordercolor='#dbe3ed', font=('Segoe UI', 10, 'bold'))
    style.map('TButton', background=[('active', '#e8f0f6'), ('disabled', '#eaf0f5')],
              foreground=[('disabled', '#94a3b8')])
    style.configure('Accent.TButton', background=ACCENT, foreground='white', borderwidth=0)
    style.map('Accent.TButton', background=[('disabled', '#dce7eb'), ('active', '#066672')],
              foreground=[('disabled', '#7d919c'), ('!disabled', 'white')])
    style.configure('Danger.TButton', foreground='#b23848')
    style.configure('TEntry', padding=8, fieldbackground='white', bordercolor='#cbd5e1')
    style.configure('TCombobox', padding=7, fieldbackground='white', arrowcolor=ACCENT)
    style.map('TCombobox', fieldbackground=[('readonly', 'white')])
    style.configure('Treeview', background='white', fieldbackground='white',
                    rowheight=36, borderwidth=0, font=('Segoe UI', 10))
    style.configure('Treeview.Heading', background='#e8eef5', foreground=INK,
                    font=('Segoe UI', 10, 'bold'), padding=(10, 10), relief='flat')
    style.map('Treeview', background=[('selected', '#d7eef0')], foreground=[('selected', '#075a64')])
    style.configure('TNotebook', borderwidth=0, background=BG)
    style.configure('TNotebook.Tab', padding=(16, 10), background='#e7edf4')
    style.map('TNotebook.Tab', background=[('selected', 'white')], foreground=[('selected', ACCENT)])


def window_size(root, width, height, minimum=(640, 480)):
    factor = max(1.0, float(root.tk.call('tk', 'scaling')) / (96 / 72))
    screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
    w, h = min(round(width * factor), screen_w - 70), min(round(height * factor), screen_h - 90)
    root.geometry(f'{w}x{h}+{max(0, (screen_w-w)//2)}+{max(0, (screen_h-h)//2 - 20)}')
    root.minsize(min(round(minimum[0]*factor), w), min(round(minimum[1]*factor), h))
