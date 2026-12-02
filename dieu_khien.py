"""Kênh lệnh stdin và sự kiện stdout giữa cửa sổ chính và tiến trình camera."""
import json
import queue
import threading

PREFIX = 'APP_EVENT '
COMMANDS = {'start': ord('s'), 'end': ord('e'), 'close': ord('q')}


def emit_event(enabled, name, **values):
    if enabled:
        print(PREFIX + json.dumps({'event': name, **values}, ensure_ascii=True), flush=True)


def read_commands(stream, commands):
    for line in stream:
        command = line.strip()
        if command in COMMANDS:
            commands.put(COMMANDS[command])
    # Nếu cửa sổ điều khiển bị đóng bất thường, camera kết thúc phiên an toàn.
    commands.put(ord('q'))


def command_queue(stream):
    commands = queue.Queue()
    threading.Thread(target=read_commands, args=(stream, commands), daemon=True).start()
    return commands
