"""Khóa tiến trình nhận diện; hệ điều hành tự nhả khóa khi tiến trình kết thúc."""
import os
from pathlib import Path


class AlreadyRunningError(RuntimeError):
    pass


class SingleInstance:
    def __init__(self, path):
        self.path = Path(path)
        self.stream = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.stream = self.path.open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                # Khóa được cả vùng vượt EOF; không sửa file của tiến trình đang giữ khóa.
                self.stream.seek(0)
                msvcrt.locking(self.stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.stream.close()
            self.stream = None
            raise AlreadyRunningError('Chuong trinh nhan dien da dang chay. '
                                      'Hay dong camera cu truoc khi mo ban moi.') from exc
        return self

    def __exit__(self, *args):
        if self.stream is not None:
            # Đóng handle nhả khóa; giữ file để tránh xóa/đổi inode khi có tiến trình chờ.
            self.stream.close()
            self.stream = None
