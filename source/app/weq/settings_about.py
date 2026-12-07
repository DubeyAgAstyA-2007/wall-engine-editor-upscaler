"""Settings > About tab and shared update download/install flow."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Callable, Optional

import shiboken6
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QMessageBox, QVBoxLayout, QWidget

import we_settings
from weq import updater
from weq.version import APP_VERSION, REPO_URL
from weq.widgets import Card
from weq.widgets.simple import make_button
from weq.workers import run_in_pool


def _set_label_kind(label: QLabel, kind: str) -> None:
    if label.objectName() != kind:
        label.setObjectName(kind)
        label.style().unpolish(label)
        label.style().polish(label)


def download_and_install(
    parent: Optional[QWidget],
    release: dict[str, Any],
    on_status: Optional[Callable[[str, str], None]] = None,
    on_finished: Optional[Callable[[bool], None]] = None,
) -> None:
    """Download the matching release asset in the background and run updater.install."""
    portable = updater.is_portable()
    asset = updater.pick_asset(release.get("assets") or [], portable=portable)
    if asset is None:
        msg = "No compatible update file found."
        if on_status is not None:
            on_status(msg, "error")
        else:
            QMessageBox.warning(parent, "Update unavailable", msg)
        if on_finished is not None:
            on_finished(False)
        return

    relay = updater.UpdateRelay(parent)

    def _handle_progress(done: int, total: int) -> None:
        if on_status is None:
            return
        if total > 0:
            pct = int(round((done / total) * 100))
            on_status(f"Downloading update... {pct}%", "warn")
        else:
            mb = done / (1024 * 1024)
            on_status(f"Downloading update... {mb:.1f} MB", "warn")

    def _work() -> Path:
        dest = Path(tempfile.mkdtemp(prefix="we_dl_"))
        return updater.download(
            asset,
            dest,
            on_progress=lambda done, total: relay.progress.emit(int(done), int(total)),
        )

    def _on_done(path: Path) -> None:
        if on_status is not None:
            on_status("Installing update...", "ok")
        if on_finished is not None:
            on_finished(True)
        updater.install(path, portable=portable)

    def _on_error(exc: Exception) -> None:
        msg = f"Update failed: {exc}"
        if on_status is not None:
            on_status(msg, "error")
        else:
            QMessageBox.warning(parent, "Update failed", msg)
        if on_finished is not None:
            on_finished(False)

    relay.progress.connect(_handle_progress)
    if on_status is not None:
        on_status("Downloading update...", "warn")
    run_in_pool(_work, on_done=_on_done, on_error=_on_error)


class AboutTab(QWidget):
    """Settings > About tab showing app version, repository link, and update controls."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._latest_release: Optional[dict[str, Any]] = None
        self._updating = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)

        info_card = Card("ABOUT", self)
        title_lbl = QLabel("Wall Engine", info_card)
        f = title_lbl.font()
        f.setBold(True)
        title_lbl.setFont(f)
        info_card.body.addWidget(title_lbl)

        ver_lbl = QLabel(f"Version {APP_VERSION}", info_card)
        ver_lbl.setObjectName("caption")
        info_card.body.addWidget(ver_lbl)

        from weq.theme import tokens
        # labelAlt is the theme's readable (4.5:1) accent text colour; Qt's default link blue vanishes on dark cards
        self.repo_lbl = QLabel(f'<a href="{REPO_URL}" style="color:{tokens().labelAlt};">{REPO_URL}</a>', info_card)
        self.repo_lbl.setTextFormat(Qt.TextFormat.RichText)
        self.repo_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.repo_lbl.setOpenExternalLinks(True)
        self.repo_lbl.setWordWrap(True)
        info_card.body.addWidget(self.repo_lbl)
        lay.addWidget(info_card)

        upd_card = Card("UPDATES", self)
        self.auto_update_cb = QCheckBox("Check for updates automatically", upd_card)
        self.auto_update_cb.setChecked(bool(we_settings.get("autoUpdate", True)))
        self.auto_update_cb.toggled.connect(self._on_auto_update_toggled)
        upd_card.body.addWidget(self.auto_update_cb)

        note_lbl = QLabel("Updates come from the official GitHub repository above, which also lists where each model is downloaded from.", upd_card)
        note_lbl.setObjectName("secondary")
        note_lbl.setWordWrap(True)
        upd_card.body.addWidget(note_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.check_btn = make_button("Check for updates", variant="primary", parent=upd_card)
        self.check_btn.clicked.connect(self._check_for_updates)
        btn_row.addWidget(self.check_btn)

        self.update_btn = make_button("Update now", variant="secondary", parent=upd_card)
        self.update_btn.setVisible(False)
        self.update_btn.clicked.connect(self._start_update)
        btn_row.addWidget(self.update_btn)
        btn_row.addStretch(1)
        upd_card.body.addLayout(btn_row)

        self.status_lbl = QLabel("", upd_card)
        self.status_lbl.setObjectName("secondary")
        self.status_lbl.setWordWrap(True)
        upd_card.body.addWidget(self.status_lbl)

        lay.addWidget(upd_card)
        lay.addStretch(1)

    def _on_auto_update_toggled(self, checked: bool) -> None:
        we_settings.set("autoUpdate", bool(checked))

    def _set_status(self, text: str, kind: str = "secondary") -> None:
        if not shiboken6.isValid(self) or not shiboken6.isValid(self.status_lbl):
            return
        self.status_lbl.setText(text)
        _set_label_kind(self.status_lbl, kind)

    def _check_for_updates(self) -> None:
        if self._updating:
            return
        self.check_btn.setEnabled(False)
        self.update_btn.setVisible(False)
        self._set_status("Checking for updates...", "secondary")
        run_in_pool(updater.latest_release, on_done=self._on_check_done, on_error=self._on_check_error)

    def _on_check_done(self, rel: Optional[dict[str, Any]]) -> None:
        if not shiboken6.isValid(self):
            return
        self.check_btn.setEnabled(True)
        if rel is None:
            self._latest_release = None
            self._set_status("Could not reach GitHub", "warn")
            return
        ver = rel.get("version", "")
        if updater.is_newer(ver, APP_VERSION):
            self._latest_release = rel
            self._set_status(f"Version {ver} is available", "ok")
            self.update_btn.setVisible(True)
        else:
            self._latest_release = None
            self._set_status("You have the latest version", "ok")

    def _on_check_error(self, _exc: Exception) -> None:
        if not shiboken6.isValid(self):
            return
        self.check_btn.setEnabled(True)
        self._latest_release = None
        self._set_status("Could not reach GitHub", "warn")

    def _start_update(self) -> None:
        if self._updating or not self._latest_release:
            return
        ans = QMessageBox.question(
            self,
            "Update Wall Engine",
            "Wall Engine will close, update and restart.",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        self._updating = True
        self.check_btn.setEnabled(False)
        self.update_btn.setEnabled(False)

        def _done(ok: bool) -> None:
            if not shiboken6.isValid(self):
                return
            if not ok:
                self._updating = False
                self.check_btn.setEnabled(True)
                self.update_btn.setEnabled(True)

        download_and_install(self, self._latest_release, on_status=self._set_status, on_finished=_done)
