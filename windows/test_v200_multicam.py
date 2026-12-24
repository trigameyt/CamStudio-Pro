"""Multicamera tests: generated pixel colors only; never access real cameras."""
import os
import tempfile
import time
import unittest
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import cv2
import numpy as np
from multicam import Device, Webcam, Sources, mix


def color(value):
    frame = np.zeros((360, 640, 3), np.uint8)
    frame[:] = value
    return frame


class FakeCapture:
    def __init__(self, *args):
        self.released = False
        self.props = {}
        self.calls = []
    def isOpened(self):
        return True
    def set(self, prop, val):
        self.calls.append(prop)
        self.props[prop] = val
        return True
    def get(self, prop):
        return self.props.get(prop, 0)
    def read(self):
        time.sleep(.02)
        return True, color((220, 30, 10))
    def release(self):
        self.released = True


class MockWebcam:
    alive = True
    def status(self): return 'Simulated'
    def __init__(self, name, frame, stamp):
        self.device = Device(0, name)
        self.packet = (stamp, frame)
    def snapshot(self, now=None):
        now = time.monotonic() if now is None else now
        return self.packet if now-self.packet[0] < 2 else None


class MixerTests(unittest.TestCase):
    def test_layouts_and_no_stretch(self):
        left = color((20, 40, 220))
        right = color((220, 40, 20))
        self.assertIs(mix(left, right, "single"), left)
        split = mix(left, right, "split")
        self.assertEqual(split.shape, left.shape)
        self.assertTrue(np.array_equal(split[180,160], left[0,0]))
        self.assertTrue(np.array_equal(split[180,480], right[0,0]))
        self.assertTrue(np.array_equal(split[0,160], (0,0,0)))
        pip = mix(left, right, "pip")
        self.assertTrue(np.array_equal(pip[60,60], left[0,0]))
        self.assertTrue(np.array_equal(pip[300,550], right[0,0]))
        self.assertTrue(np.array_equal(mix(left, None, "split")[180,480], (0,0,0)))

    def test_three_inputs_switch_and_expire(self):
        sources = Sources()
        red, blue, green = color((0,0,255)), color((255,0,0)), color((0,255,0))
        sources.set_phone(red, 10)
        sources.webcams["A"] = MockWebcam("USB camera A", blue, 10)
        sources.webcams["B"] = MockWebcam("USB camera B", green, 10)
        sources.configure("A", "phone", "split")
        changed, frame, desc = sources.current(10.1)
        self.assertTrue(changed)
        self.assertIn("Android", desc)
        self.assertTrue(np.array_equal(frame[180,160], blue[0,0]))
        self.assertTrue(np.array_equal(frame[180,480], red[0,0]))
        self.assertFalse(sources.current(10.2)[0])
        sources.configure("B", "A", "pip")
        changed, frame, desc = sources.current(10.3)
        self.assertTrue(changed)
        self.assertIn("USB camera B", desc)
        self.assertTrue(np.array_equal(frame[60,60], green[0,0]))
        self.assertTrue(np.array_equal(frame[300,550], blue[0,0]))
        changed, frame, _ = sources.current(13)
        self.assertTrue(changed)
        self.assertIsNone(frame)

    def test_background_worker_drops_frames_and_releases_driver(self):
        driver = FakeCapture()
        worker = Webcam(Device(0, "Fake"), (1920,1080,30), factory=lambda *_: driver)
        worker.start()
        deadline = time.monotonic()+2
        while worker.snapshot() is None and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertIsNotNone(worker.snapshot())
        self.assertEqual(driver.props[cv2.CAP_PROP_FRAME_WIDTH], 1920)
        self.assertEqual(driver.props[cv2.CAP_PROP_FPS], 30)
        self.assertEqual(driver.calls[-1], cv2.CAP_PROP_FOURCC)
        self.assertIn("MJPG", worker.status())
        worker.stop()
        self.assertIsNone(worker.snapshot())
        deadline = time.monotonic()+2
        while worker.alive and time.monotonic() < deadline:
            time.sleep(.02)
        self.assertFalse(worker.alive)
        self.assertTrue(driver.released)

    def test_mixer_to_preview_and_virtual_output(self):
        with tempfile.TemporaryDirectory() as folder:
            os.environ["APPDATA"] = folder
            os.environ["LOCALAPPDATA"] = folder
            from PySide6.QtWidgets import QApplication
            import app as module
            module.APP_DIR = Path(folder)
            module.CONFIG = Path(folder)/"config.json"
            qt = QApplication.instance() or QApplication([])
            w = module.Studio()
            w._really_quit = True
            w._tray_enabled = False
            w.usb_monitor.stop()
            # Explicit calls drive this integration test; do not race the real timer.
            w.frame_timer.stop()
            w._save_config = lambda: None
            w.settings.mirror = False
            w.sources.set_phone(color((0,0,255)))
            w.sources.webcams["A"] = MockWebcam("Simulated USB", color((255,0,0)), time.monotonic())
            w.sources.configure("A","phone","split")
            w._poll_latest_frame()
            self.assertIsNotNone(w.last_pixmap)
            self.assertTrue(np.array_equal(w.last_raw_frame[180,160], (255,0,0)))
            self.assertTrue(np.array_equal(w.last_raw_frame[180,480], (0,0,255)))
            class Virtual:
                def __init__(self): self.frames = []
                def send(self, image): self.frames.append(image.copy())
                def close(self): pass
            output = Virtual()
            w.vcam = output
            w.sources.set_phone(color((0,0,255)))
            w._next_mixer_at = 0
            w._poll_latest_frame()
            deadline = time.monotonic()+5
            while not output.frames and time.monotonic()<deadline:
                w._drain_output()
                qt.processEvents()
                time.sleep(.02)
            self.assertTrue(output.frames)
            self.assertEqual(output.frames[0].shape,(720,1280,3))
            # Disconnect all sources; no old camera frame may remain in app.
            w.sources.webcams.clear()
            w.sources.phone = None
            w._next_mixer_at = 0
            w._poll_latest_frame()
            self.assertIsNone(w.last_raw_frame)
            self.assertIsNone(w.last_pixmap)
            self.assertIsNone(w.vcam)
            w.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
