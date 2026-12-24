"""Multicamera controls; opening a physical camera always requires a click."""
from PySide6.QtWidgets import (QFrame, QLabel, QComboBox, QPushButton, QVBoxLayout,
                               QHBoxLayout, QMessageBox)
from multicam import enumerate_devices, MODES


class MultiCamPanel(QFrame):
    def __init__(self, studio):
        super().__init__()
        self.studio = studio
        self.sources = studio.sources
        self.setObjectName("ModernCard")
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 17, 18, 17)
        title = QLabel("Webcams USB / multicaméra")
        title.setStyleSheet("font-size:16px; font-weight:700;")
        box.addWidget(title)
        info = QLabel("Connecte jusqu’à deux webcams USB en plus du téléphone. La vidéo reste locale.")
        info.setWordWrap(True)
        box.addWidget(info)
        scan = QPushButton("Détecter les webcams")
        scan.clicked.connect(self.scan)
        box.addWidget(scan)
        self.scan_status = QLabel("Clique sur Détecter les webcams pour commencer.")
        self.scan_status.setWordWrap(True)
        box.addWidget(self.scan_status)
        self.slots = {}
        for slot in ("A", "B"):
            box.addWidget(QLabel("USB "+slot))
            row = QHBoxLayout()
            devices = QComboBox()
            devices.setMinimumWidth(170)
            modes = QComboBox()
            modes.addItems(MODES)
            start = QPushButton("Ouvrir")
            stop = QPushButton("Fermer")
            settings = QPushButton("Réglages du pilote")
            start.clicked.connect(lambda checked=False, s=slot: self.open(s))
            stop.clicked.connect(lambda checked=False, s=slot: self.close_slot(s))
            settings.clicked.connect(lambda checked=False, s=slot: self.driver(s))
            row.addWidget(devices, 2)
            row.addWidget(modes, 1)
            box.addLayout(row)
            actions = QHBoxLayout()
            for widget in (start, stop, settings):
                actions.addWidget(widget)
            box.addLayout(actions)
            state = QLabel("Déconnectée")
            state.setWordWrap(True)
            box.addWidget(state)
            self.slots[slot] = (devices, modes, start, stop, settings, state)
        box.addWidget(QLabel("Composition de la vidéo"))
        self.primary = QComboBox()
        self.secondary = QComboBox()
        self.layout_mode = QComboBox()
        self.primary.addItem("Automatique", "auto")
        self.primary.setProperty("_cs_translate_items", True)
        self.secondary.setProperty("_cs_translate_items", True)
        self.layout_mode.setProperty("_cs_translate_items", True)
        for combo in (self.primary, self.secondary):
            for name, ident in (("Téléphone", "phone"), ("USB A", "A"), ("USB B", "B")):
                combo.addItem(name, ident)
        for name, ident in (("Plein écran", "single"), ("Côte à côte", "split"), ("Incrustation", "pip")):
            self.layout_mode.addItem(name, ident)
        for name, combo in (("Source principale", self.primary), ("Source secondaire", self.secondary),
                            ("Disposition", self.layout_mode)):
            row = QHBoxLayout()
            row.addWidget(QLabel(name))
            row.addWidget(combo, 1)
            box.addLayout(row)
            combo.currentIndexChanged.connect(self.configure)
        self.configuration_status = QLabel("")
        self.configuration_status.setWordWrap(True)
        box.addWidget(self.configuration_status)
        preview = QPushButton("Voir le retour vidéo")
        preview.clicked.connect(lambda: studio._modern_ui.go("camera"))
        box.addWidget(preview)
        self.configure()
        self.refresh()

    def scan(self):
        try:
            devices = enumerate_devices()
        except Exception as exc:
            self.scan_status.setText("Détection impossible : "+str(exc)[:120])
            return
        for combo, *_ in self.slots.values():
            previous = combo.currentData()
            combo.clear()
            for device in devices:
                combo.addItem(device.name, device)
            for i in range(combo.count()):
                if combo.itemData(i) == previous:
                    combo.setCurrentIndex(i)
                    break
        self.scan_status.setText(f"Webcams détectées : {len(devices)}" if devices else
                                 "Aucune webcam USB détectée. Vérifie le câble USB.")
        self.refresh()

    def open(self, slot):
        devices, modes, *_ = self.slots[slot]
        device = devices.currentData()
        if device is None:
            return
        try:
            current = enumerate_devices()
            # Revalidate identity so hot-plug cannot silently open another camera.
            match = next((d for d in current if (device.path and d.path == device.path) or
                          (not device.path and d.index == device.index and d.name == device.name)), None)
            if match is None:
                raise ValueError("Webcam introuvable. Relance la détection.")
            self.sources.connect(slot, match, MODES[modes.currentText()])
        except Exception as exc:
            QMessageBox.warning(self, "Webcam", str(exc))
            return
        index = self.primary.findData(self.sources.primary)
        if index >= 0:
            self.primary.setCurrentIndex(index)
        self.refresh()

    def close_slot(self, slot):
        self.sources.disconnect(slot)
        self.studio._next_mixer_at = 0.0
        self.studio._output_future = None
        self.studio._reset_fast_output()
        self.refresh()

    def driver(self, slot):
        worker = self.sources.webcams.get(slot)
        if worker:
            worker.settings_dialog()

    def configure(self, *_):
        a, b, layout = self.primary.currentData(), self.secondary.currentData(), self.layout_mode.currentData()
        self.secondary.setEnabled(layout != "single")
        if a == b and layout != "single":
            b = next(key for key in ("phone", "A", "B") if key != a)
            self.secondary.blockSignals(True)
            self.secondary.setCurrentIndex(self.secondary.findData(b))
            self.secondary.blockSignals(False)
        self.configuration_status.clear()
        self.sources.configure(a, b, layout)
        self.studio._next_mixer_at = 0.0
        self.studio._output_future = None
        self.studio._reset_fast_output()

    def refresh(self):
        for slot, (devices, modes, start, stop, settings, state) in self.slots.items():
            worker = self.sources.webcams.get(slot)
            active = worker is not None and worker.alive
            devices.setEnabled(not active)
            modes.setEnabled(not active)
            start.setEnabled(not active and devices.count() > 0)
            stop.setEnabled(worker is not None)
            settings.setEnabled(active and worker.snapshot() is not None)
            state.setText(worker.status() if worker is not None else "Déconnectée")
