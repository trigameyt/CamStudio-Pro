"""Independent local webcam workers and a bounded two-input mixer."""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
import cv2
import numpy as np

MODES = {"1080p / 30 FPS": (1920, 1080, 30), "720p / 60 FPS": (1280, 720, 60),
         "720p / 30 FPS": (1280, 720, 30)}
STALE_SECONDS = 2.0


@dataclass(frozen=True)
class Device:
    index: int
    name: str
    path: str = ''


def enumerate_devices():
    """DirectShow index/name pairs, without opening or reading any camera."""
    from cv2_enumerate_cameras import enumerate_cameras
    devices = []
    for item in enumerate_cameras(cv2.CAP_DSHOW):
        name = item.name
        # Do not feed our own virtual output back into the mixer.
        if any(word in name.lower() for word in ("virtual", "virtuelle", "obs camera", "camstudio", "droidcam")):
            continue
        devices.append(Device(item.index, name, item.path or ''))
    return devices


class Webcam:
    """Only the capture thread touches the driver; just one recent frame is kept."""
    def __init__(self, device, mode, factory=cv2.VideoCapture):
        self.device, self.mode = device, mode
        self.factory = factory
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._settings = threading.Event()
        self._latest = None
        self._status = "Ouverture…"
        self._thread = threading.Thread(target=self._run, name=f"webcam-{device.index}", daemon=True)

    def start(self):
        self._thread.start()

    @property
    def alive(self):
        return self._thread.is_alive()

    def stop(self):
        self._stop.set()
        with self._lock:
            self._latest = None

    def settings_dialog(self):
        self._settings.set()

    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        with self._lock:
            recent = self._latest
            if self._stop.is_set() or recent is None or now - recent[0] > STALE_SECONDS:
                return None
            return recent

    def status(self):
        with self._lock:
            return self._status

    def _report(self, value):
        with self._lock:
            self._status = value

    def _run(self):
        cap = None
        try:
            cap = self.factory(self.device.index, cv2.CAP_DSHOW)
            if not cap.isOpened():
                self._report("Impossible d’ouvrir cette webcam (occupée ou débranchée).")
                return
            w, h, fps = self.mode
            # DirectShow restarts the graph when dimensions or FPS change.
            # Setting MJPG first silently reverted the Brio 500 to YUY2,
            # whose limits are 1080p/5 and 720p/10. Set codec last.
            for prop, value in ((cv2.CAP_PROP_FRAME_WIDTH, w), (cv2.CAP_PROP_FRAME_HEIGHT, h),
                                (cv2.CAP_PROP_FPS, fps),
                                (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))):
                cap.set(prop, value)
            codec = ""
            try:
                value = int(cap.get(cv2.CAP_PROP_FOURCC))
                codec = ''.join(chr((value >> (8*i)) & 255) for i in range(4))
                if not codec.isascii() or not codec.isalnum():
                    codec = ""
            except (AttributeError, TypeError, ValueError, cv2.error):
                pass
            codec_label = f" · {codec}" if codec else ""
            self._report("En attente d’image…")
            failures = 0
            count, started = 0, time.monotonic()
            measured = 0.0
            while not self._stop.is_set():
                if self._settings.is_set():
                    self._settings.clear()
                    try:
                        if not cap.set(cv2.CAP_PROP_SETTINGS, 1):
                            self._report("Réglages du pilote non disponibles.")
                    except cv2.error:
                        self._report("Réglages du pilote non disponibles.")
                ok, frame = cap.read()
                if self._stop.is_set():
                    break
                if not ok or frame is None or not frame.size:
                    failures += 1
                    if failures >= 20:
                        self._report("Webcam inaccessible. Rebranche-la puis reconnecte.")
                        break
                    self._stop.wait(.1)
                    continue
                failures = 0
                stamp = time.monotonic()
                count += 1
                if stamp-started >= .7:
                    measured = count/(stamp-started)
                    count, started = 0, stamp
                with self._lock:
                    if self._stop.is_set():
                        break
                    self._latest = (stamp, frame)
                    self._status = (f"{frame.shape[1]} × {frame.shape[0]} · {measured:.1f} FPS" if measured else
                                    f"{frame.shape[1]} × {frame.shape[0]} · direct") + codec_label
        except Exception as exc:
            self._report(f"Erreur webcam : {str(exc)[:100]}")
        finally:
            if cap is not None:
                cap.release()
            with self._lock:
                self._latest = None
                if self._stop.is_set():
                    self._status = "Déconnectée"


def _fit(frame, width, height):
    canvas = np.zeros((height, width, 3), np.uint8)
    if frame is None:
        return canvas
    h, w = frame.shape[:2]
    factor = min(width/w, height/h)
    size = (max(1, round(w*factor)), max(1, round(h*factor)))
    resized = cv2.resize(frame, size, interpolation=cv2.INTER_AREA if factor < 1 else cv2.INTER_LINEAR)
    x, y = (width-size[0])//2, (height-size[1])//2
    canvas[y:y+size[1], x:x+size[0]] = resized
    return canvas


def mix(primary, secondary, layout):
    """BGR; no stretching, missing inputs are black, single input stays native."""
    if layout == "single":
        return primary
    if primary is None and secondary is None:
        return None
    reference = primary if primary is not None else secondary
    width = max(320, min(1920, reference.shape[1]))
    height = round(width * 9/16)
    if layout == "split":
        half = width//2
        return np.concatenate((_fit(primary, half, height),
                               _fit(secondary, width-half, height)), axis=1)
    canvas = _fit(primary, width, height)
    inset_w, inset_h = round(width*.31), round(height*.31)
    x, y = width-inset_w-12, height-inset_h-12
    canvas[y-2:y+inset_h+2, x-2:x+inset_w+2] = 180
    canvas[y:y+inset_h, x:x+inset_w] = _fit(secondary, inset_w, inset_h)
    return canvas


class Sources:
    """Two independent USB slots plus the original Android input."""
    def __init__(self):
        self.webcams = {}
        self.retiring = []
        self.phone = None
        self.primary, self.secondary, self.layout = "auto", "phone", "single"
        self._last_token = None

    def connect(self, slot, device, mode):
        self.retiring = [worker for worker in self.retiring if worker.alive]
        if any((w.device.index == device.index or (device.path and w.device.path == device.path)) and w.alive for w in
               list(self.webcams.values()) + self.retiring):
            raise ValueError("Cette webcam est déjà ouverte. Déconnecte-la d’abord.")
        self.disconnect(slot)
        worker = Webcam(device, mode)
        self.webcams[slot] = worker
        worker.start()
        if self.primary == "auto":
            self.primary = slot

    def disconnect(self, slot):
        worker = self.webcams.pop(slot, None)
        if worker is not None:
            worker.stop()
            self.retiring.append(worker)

    def close(self):
        for slot in list(self.webcams):
            self.disconnect(slot)
        self.phone = None

    def set_phone(self, frame, now=None):
        self.phone = (time.monotonic() if now is None else now, frame)

    def configure(self, primary, secondary, layout):
        self.primary, self.secondary, self.layout = primary, secondary, layout

    def current(self, now=None):
        """Return (changed, frame, labels) without queuing old frames."""
        now = time.monotonic() if now is None else now
        available = {slot: worker.snapshot(now) for slot, worker in self.webcams.items()}
        available["phone"] = self.phone if self.phone and now-self.phone[0] <= STALE_SECONDS else None
        primary = self.primary
        if primary == "auto":
            primary = next((key for key in ("A", "B", "phone") if available.get(key) and (self.layout == "single" or key != self.secondary)), "phone")
        secondary = self.secondary if self.layout != "single" else None
        a = available.get(primary)
        b = available.get(secondary) if secondary != primary else None
        token = (primary, secondary, self.layout, a[0] if a else None, b[0] if b else None)
        if token == self._last_token:
            return False, None, ""
        self._last_token = token
        if a is None and b is None:
            return True, None, ""
        descriptions = []
        for key, packet in ((primary, a), (secondary, b)):
            if key is None:
                continue
            name = self.webcams[key].device.name if key in self.webcams else ("Android" if key == "phone" else "USB "+key)
            if packet is not None:
                frame = packet[1]
                descriptions.append(f"{name} {frame.shape[1]}×{frame.shape[0]}")
            else:
                descriptions.append(f"{name}: hors ligne")
        return True, mix(a[1] if a else None, b[1] if b else None, self.layout), " | ".join(descriptions)

    def active(self):
        now = time.monotonic()
        return bool((self.phone and now-self.phone[0] <= STALE_SECONDS) or
                    any(w.snapshot(now) is not None for w in self.webcams.values()))
