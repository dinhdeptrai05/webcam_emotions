"""Vẽ video và bảng số liệu ở kích thước hiển thị, tránh phóng bitmap chữ."""
import sys

import cv2
import numpy as np


def video_bounds():
    width, height = 1380, 820
    if sys.platform == 'win32':
        import ctypes
        width = min(width, ctypes.windll.user32.GetSystemMetrics(0) - 80)
        height = min(height, ctypes.windll.user32.GetSystemMetrics(1) - 140)
    return max(800, width), max(560, height)


def compose_video(frame, lines, emotion_colors, bounds):
    width, max_height = bounds
    panel_width = 400
    camera_width = width - panel_width
    ratio = min(camera_width / frame.shape[1], max_height / frame.shape[0])
    image_width = max(1, round(frame.shape[1] * ratio))
    image_height = max(1, round(frame.shape[0] * ratio))
    line_height = min(28, max(21, (max_height - 85) // max(1, len(lines))))
    height = min(max_height, max(image_height, len(lines) * line_height + 85))
    canvas = np.full((height, width, 3), (32, 24, 18), dtype=np.uint8)
    image = cv2.resize(frame, (image_width, image_height),
                       interpolation=cv2.INTER_CUBIC if ratio > 1 else cv2.INTER_AREA)
    top, left = (height - image_height) // 2, (camera_width - image_width) // 2
    canvas[top:top + image_height, left:left + image_width] = image
    canvas[:, camera_width:] = (250, 247, 243)
    cv2.putText(canvas, 'EMOTION STUDIO', (camera_width + 22, 33),
                cv2.FONT_HERSHEY_SIMPLEX, 0.65, (59, 36, 20), 2, cv2.LINE_AA)
    cv2.line(canvas, (camera_width + 22, 49), (width - 22, 49), (224, 216, 205), 1)
    for i, line in enumerate(lines):
        y = 78 + i * line_height
        label = line.split(':', 1)[0]
        color = emotion_colors.get(label)
        if color is not None:
            cv2.circle(canvas, (camera_width + 26, y - 5), 4, color, -1, cv2.LINE_AA)
        x = camera_width + (40 if color is not None else 22)
        font_scale = 0.47
        text_width = cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, font_scale, 1)[0][0]
        if text_width > width - x - 18:
            font_scale *= (width - x - 18) / text_width
        cv2.putText(canvas, line, (x, y), cv2.FONT_HERSHEY_SIMPLEX,
                    font_scale, (87, 65, 45), 1, cv2.LINE_AA)
    return canvas
