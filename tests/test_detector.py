"""Checks the detector against synthetic 'Skip' buttons drawn over changing backgrounds.

Run:  python3 -m pytest tests
"""
import cv2
import numpy as np

from skipper.detector import SkipDetector

W, H = 1280, 720
BTN = (980, 520, 200, 64)  # x, y, w, h of the fake Skip button


def background(seed):
    rng = np.random.default_rng(seed)
    small = rng.integers(0, 255, (18, 32, 3), dtype=np.uint8)
    return cv2.resize(small, (W, H), interpolation=cv2.INTER_CUBIC)


def draw_skip(frame, dx=0, dy=0):
    x, y, w, h = BTN
    x, y = x + dx, y + dy
    overlay = frame.copy()
    cv2.rectangle(overlay, (x, y), (x + w, y + h), (30, 30, 30), -1)
    frame[:] = cv2.addWeighted(overlay, 0.75, frame, 0.25, 0)  # translucent pill
    cv2.putText(frame, "Skip", (x + 28, y + 44), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 3)
    pts = np.array([[x + 135, y + 20], [x + 135, y + 46], [x + 155, y + 33]])
    cv2.fillPoly(frame, [pts], (255, 255, 255))
    cv2.line(frame, (x + 160, y + 20), (x + 160, y + 46), (255, 255, 255), 3)
    return frame


def make_detector(tmp_path):
    det = SkipDetector(tmp_path / "templates", threshold=0.7)
    teach = draw_skip(background(1))
    det.add_template(teach, BTN)
    return det


def test_finds_button_on_new_background(tmp_path):
    det = make_detector(tmp_path)
    for seed in range(10, 20):
        score, box = det.detect(draw_skip(background(seed), dx=6, dy=-4))
        assert det.is_match(score), f"seed {seed}: score {score:.2f}"
        assert abs(box[0] - (BTN[0] + 6)) <= 4 and abs(box[1] - (BTN[1] - 4)) <= 4


def test_ignores_frames_without_button(tmp_path):
    det = make_detector(tmp_path)
    for seed in range(30, 40):
        score, _ = det.detect(background(seed))
        assert not det.is_match(score), f"seed {seed}: false match {score:.2f}"


def test_ignores_other_text(tmp_path):
    det = make_detector(tmp_path)
    frame = background(50)
    x, y, w, h = BTN
    cv2.rectangle(frame, (x, y), (x + w, y + h), (30, 30, 30), -1)
    cv2.putText(frame, "Visit site", (x + 10, y + 44), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    score, _ = det.detect(frame)
    assert not det.is_match(score), f"false match on other text: {score:.2f}"


def test_no_templates_means_no_match(tmp_path):
    det = SkipDetector(tmp_path / "empty")
    assert det.detect(background(1)) == (0.0, None)
