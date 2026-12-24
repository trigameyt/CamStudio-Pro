"""Validate real 60-Hz pacing with generated frames (no webcam access)."""
import os
import time
import tempfile
import unittest
from pathlib import Path
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import numpy as np
from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QApplication
from output_clock import FrameClock


class Capture:
    def __init__(self):
        self.times = []
        self.values = []
    def send(self, frame):
        assert frame.shape == (720,1280,3)
        self.times.append(time.monotonic())
        self.values.append(int(frame[360,640,0]))
    def close(self):
        pass


class CadenceTests(unittest.TestCase):
    def test_exact_sixty_and_no_catchup(self):
        c = FrameClock(60)
        self.assertEqual(sum(c.due(i/1000) for i in range(1000)), 60)
        self.assertTrue(c.due(3.0))
        self.assertFalse(c.due(3.0))
        c.reset()
        self.assertTrue(c.due(9.0))

    def test_ui_pipeline_sixty_fresh_and_repeated(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["APPDATA"] = tmp
            os.environ["LOCALAPPDATA"] = tmp
            import app as module
            module.APP_DIR=Path(tmp)
            module.CONFIG=Path(tmp)/"config.json"
            qt=QApplication.instance() or QApplication([])
            w=module.Studio()
            w._save_config=lambda:None
            w._really_quit=True
            w._tray_enabled=False
            w.usb_monitor.stop()
            w._change_output_mode("720p / 60 FPS", quiet=True)
            assert w._effective_output_fps() == 60
            assert w.frame_timer.interval() == 4
            w.sources.configure("phone","A","single")
            w.settings = module.ImageSettings()
            frames=[np.full((720,1280,3),20+20*i,np.uint8) for i in range(9)]
            for rate in (60,30):
                w._reset_fast_output()
                cam=Capture()
                w.vcam=cam
                idx=[0]
                generator=QTimer()
                generator.setTimerType(Qt.TimerType.PreciseTimer)
                generator.setInterval(3)
                input_clock=FrameClock(rate)
                def inject():
                    now=time.monotonic()
                    if input_clock.due(now):
                        idx[0]+=1
                        w.sources.set_phone(frames[idx[0]%len(frames)],now)
                generator.timeout.connect(inject)
                generator.start()
                deadline=time.monotonic()+3.8
                while time.monotonic()<deadline:
                    qt.processEvents()
                    time.sleep(.001)
                generator.stop()
                n=len(cam.times)
                self.assertGreater(n,170)
                elapsed=cam.times[-1]-cam.times[0]
                sent=(n-1)/elapsed
                fresh=sum(a!=b for a,b in zip(cam.values,cam.values[1:]))/elapsed
                print(f"INPUT_{rate}: sent={sent:.1f} FPS fresh={fresh:.1f} FPS",flush=True)
                self.assertGreaterEqual(sent,55)
                self.assertLessEqual(sent,61)
                if rate==60:
                    self.assertGreaterEqual(fresh,40)
                else:
                    self.assertGreaterEqual(fresh,23)
                    self.assertLessEqual(fresh,32)
                w.vcam=None
                w.sources.phone=None
                w._output_future=None
                w._reset_fast_output()
                w._next_mixer_at=0
                w._poll_latest_frame()
            w._change_output_mode("1080p / 30 FPS (agrandi si nécessaire)",quiet=True)
            self.assertEqual(w._effective_output_fps(),30)
            self.assertEqual(w.frame_timer.interval(),15)
            w.close()


if __name__=="__main__":
    unittest.main(verbosity=2)
