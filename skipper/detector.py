"""Finds the YouTube "Skip" button in a camera frame.

Uses template matching: during setup you draw a box around a real Skip button
in the live view, and that crop is saved as a template. Several templates can
be saved (e.g. portrait and landscape, or after YouTube restyles the button).
"""
from pathlib import Path

import cv2
import numpy as np


def _prep(img):
    if img.ndim == 3:
        img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.GaussianBlur(img, (3, 3), 0)


# Public alias: prepare a frame once, then call detect() on it for several regions.
# detect() treats any single-channel (2-D) image as already prepared.
prepare = _prep


class SkipDetector:
    def __init__(self, template_dir, threshold=0.7, scales=(0.9, 1.0, 1.1)):
        self.template_dir = Path(template_dir)
        self.threshold = threshold
        self.scales = list(scales)
        self.templates = []
        self.reload()

    def reload(self):
        self.templates = []
        self.template_dir.mkdir(parents=True, exist_ok=True)
        for path in sorted(self.template_dir.glob("*.png")):
            img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                self.templates.append((path.name, _prep(img)))

    def add_template(self, frame, box):
        """Crop box=[x, y, w, h] out of frame and save it as a new template."""
        x, y, w, h = (int(v) for v in box)
        crop = frame[y : y + h, x : x + w]
        if crop.size == 0 or w < 8 or h < 8:
            raise ValueError("Selection too small")
        n = len(list(self.template_dir.glob("skip_*.png")))
        path = self.template_dir / f"skip_{n + 1:02d}.png"
        cv2.imwrite(str(path), crop)
        self.reload()
        return path

    def clear_templates(self):
        for path in self.template_dir.glob("*.png"):
            path.unlink()
        self.reload()

    def detect(self, frame, roi=None):
        """Return (score, box) for the best match. box is [x, y, w, h] or None.

        roi=[x, y, w, h] limits the search to that part of the frame.
        """
        if not self.templates:
            return 0.0, None
        gray = frame if frame.ndim == 2 else _prep(frame)
        ox, oy = 0, 0
        if roi:
            x, y, w, h = (int(v) for v in roi)
            x, y = max(0, x), max(0, y)
            gray = gray[y : y + h, x : x + w]
            ox, oy = x, y

        best_score, best_box = 0.0, None
        for _name, tmpl in self.templates:
            for s in self.scales:
                t = tmpl if s == 1.0 else cv2.resize(tmpl, None, fx=s, fy=s)
                th, tw = t.shape[:2]
                if th > gray.shape[0] or tw > gray.shape[1] or th < 4 or tw < 4:
                    continue
                res = cv2.matchTemplate(gray, t, cv2.TM_CCOEFF_NORMED)
                res = np.nan_to_num(res, nan=0.0, posinf=0.0, neginf=0.0)
                _, score, _, loc = cv2.minMaxLoc(res)
                if score > best_score:
                    best_score = float(score)
                    best_box = [loc[0] + ox, loc[1] + oy, tw, th]
        return best_score, best_box

    def is_match(self, score):
        return score >= self.threshold
