"""Tk-based camera controls panel UI, split out from `camera_session.py` so
that module never has to import a GUI toolkit. See `doc/camera-controls-ui.md`.
"""

import logging
import queue
import threading
from typing import Dict, Optional, Tuple

LOGGER = logging.getLogger("SuperEagleEye")


class CameraControlsUI:
    """Tk-based controls panel, replacing the old cv2 trackbar window.

    Owns a single process-wide Tk root/mainloop on its own daemon thread.
    Tkinter widgets may only be touched from that thread, so every other
    thread talks to it exclusively through `_queue` (never calls Tk APIs
    directly), and the Tk thread talks back to `CameraSession` only through
    methods that are already documented as thread-safe on their own
    (`request_property_value()`, `reset_camera_properties()`,
    `close_controls_panel()`).
    """

    REFRESH_INTERVAL_MS = 200
    QUEUE_POLL_INTERVAL_MS = 50

    def __init__(self) -> None:
        self._queue: "queue.Queue[Tuple[str, object]]" = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._root = None
        self._panels: Dict[str, object] = {}
        self._ready_event = threading.Event()
        self._dashboard = None
        self._dashboard_requested = threading.Event()
        self._version_dialog = None
        self._version_check_id = 0
        self._version_status = None
        self._version_buttons = None

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="camera-controls-ui", daemon=True)
        self._thread.start()
        self._ready_event.wait(timeout=5)

    def stop(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            return
        self._queue.put(("shutdown", None))
        self._thread.join(timeout=3)

    def open_panel(self, session: "CameraSession") -> None:
        self._queue.put(("open", session))

    def close_panel(self, camera_id: str) -> None:
        self._queue.put(("close", camera_id))

    def open_dashboard(self, router) -> bool:
        if self._root is None or self._thread is None or not self._thread.is_alive():
            return False
        if not self._dashboard_requested.is_set():
            self._dashboard_requested.set()
            self._queue.put(("dashboard", router))
        return True

    def open_version_info(self, current_version: str) -> bool:
        if self._root is None or self._thread is None or not self._thread.is_alive():
            return False
        self._queue.put(("version_info", current_version))
        return True

    # --- Tk thread only below this point -----------------------------

    def _run(self) -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
        except Exception:
            LOGGER.exception("camera_ui_initialization_failed")
            self._ready_event.set()
            return
        self._tk = tk
        root.withdraw()
        self._root = root
        self._ready_event.set()
        root.after(self.QUEUE_POLL_INTERVAL_MS, self._drain_queue)
        try:
            root.mainloop()
        finally:
            if self._dashboard is not None:
                self._dashboard.stop()
                self._dashboard = None
            root.destroy()
            self._version_dialog = None
            self._version_status = None
            self._version_buttons = None
            self._root = None

    def _drain_queue(self) -> None:
        try:
            while True:
                action, payload = self._queue.get_nowait()
                if action == "open":
                    self._open_panel_on_tk_thread(payload)
                elif action == "close":
                    self._close_panel_on_tk_thread(payload)
                elif action == "dashboard":
                    self._dashboard_requested.clear()
                    try:
                        if self._dashboard is None:
                            from see_runtime.dashboard import CameraDashboard

                            self._dashboard = CameraDashboard(self._root, payload, self.open_version_info)
                        self._dashboard.show()
                    except Exception:
                        LOGGER.exception("camera_dashboard_open_failed", extra={"console": True})
                elif action == "version_info":
                    self._show_version_info(payload)
                elif action == "release_checked":
                    self._finish_release_check(*payload)
                elif action == "shutdown":
                    for camera_id in list(self._panels):
                        self._close_panel_on_tk_thread(camera_id)
                    self._root.quit()
                    return
        except queue.Empty:
            pass
        self._root.after(self.QUEUE_POLL_INTERVAL_MS, self._drain_queue)

    def _show_version_info(self, current_version: str) -> None:
        from tkinter import ttk

        if self._version_dialog is not None and self._version_dialog.winfo_exists():
            self._version_dialog.lift()
            self._version_dialog.focus_set()
            return

        dialog = self._tk.Toplevel(self._root)
        self._version_dialog = dialog
        dialog.title("SuperEagleEye｜版本資訊")
        dialog.resizable(False, False)
        dialog.bind("<Escape>", lambda event: dialog.destroy())
        content = ttk.Frame(dialog, padding=20)
        content.pack(fill="both", expand=True)
        ttk.Label(content, text=f"目前版本 {current_version}").pack(anchor="w")
        status = ttk.Label(content, text="正在查詢 GitHub Release…", wraplength=320, padding=(0, 8))
        status.pack(anchor="w")
        buttons = ttk.Frame(content)
        buttons.pack(anchor="e")
        ttk.Button(buttons, text="關閉", command=dialog.destroy).pack(side="right")
        self._version_status = status
        self._version_buttons = buttons
        self._version_check_id += 1
        check_id = self._version_check_id

        def check():
            from see_runtime.release_updates import check_for_update

            result, tag = check_for_update(current_version)
            self._queue.put(("release_checked", (check_id, result, tag)))

        threading.Thread(target=check, name="github-release-check", daemon=True).start()
        dialog.lift()
        dialog.focus_set()

    def _finish_release_check(self, check_id, result, tag) -> None:
        dialog = self._version_dialog
        if check_id != self._version_check_id or not dialog.winfo_exists():
            return
        status = self._version_status
        if result == "current":
            status.configure(text="目前已是最新正式版本。")
        elif result == "unavailable":
            status.configure(text="目前無法查詢 GitHub。請關閉視窗後再試。")
        else:
            import webbrowser
            from tkinter import ttk
            from see_runtime.release_updates import RELEASE_PAGE

            status.configure(text=f"正式版本 {tag} 已發布。要前往 GitHub 下載更新嗎？")

            def open_release():
                try:
                    if webbrowser.open(f"{RELEASE_PAGE}/{tag}"):
                        dialog.destroy()
                        return
                except (OSError, webbrowser.Error):
                    pass
                status.configure(text="無法開啟瀏覽器。請從專案的 GitHub Releases 下載。")

            ttk.Button(self._version_buttons, text="前往下載", command=open_release).pack(side="left", padx=(0, 8))

    def _open_panel_on_tk_thread(self, session: "CameraSession") -> None:
        tk = self._tk
        camera_id = session.camera_id
        existing = self._panels.get(camera_id)
        if existing is not None:
            existing["toplevel"].lift()
            return

        toplevel = tk.Toplevel(self._root)
        toplevel.title(f"{camera_id} controls")

        def handle_close() -> None:
            session.close_controls_panel()
            self._close_panel_on_tk_thread(camera_id)

        toplevel.protocol("WM_DELETE_WINDOW", handle_close)

        sliders: Dict[str, object] = {}
        labels: Dict[str, object] = {}
        for spec in session.CAMERA_PROP_SPECS:
            name = spec["name"]
            range_min, range_max = session.camera_prop_ranges.get(name, (0, int(spec["max"])))
            row = tk.Frame(toplevel)
            row.pack(fill="x", padx=8, pady=4)
            tk.Label(row, text=name, width=12, anchor="w").pack(side="left")
            label = tk.Label(row, text="", width=16, anchor="w")
            label.pack(side="right")

            def on_change(value, _name=name):
                session.request_property_value(_name, int(float(value)))

            # Create without `command` so the initial `.set()` below (and any
            # later silent range/clamp correction) can never masquerade as a
            # user-driven request; `command` is attached only afterward, so
            # only real user drags reach `request_property_value()`.
            scale = tk.Scale(
                toplevel,
                from_=range_min,
                to=range_max,
                orient="horizontal",
                length=260,
            )
            scale.set(int(session.camera_prop_cache.get(name, spec["default"])))
            scale.config(command=on_change)
            scale.pack(fill="x", padx=8)
            sliders[name] = scale
            labels[name] = label

        def handle_reset() -> None:
            session.reset_camera_properties()
            for spec in session.CAMERA_PROP_SPECS:
                name = spec["name"]
                scale = sliders[name]
                cmd = scale["command"]
                scale["command"] = ""
                scale.set(int(spec["default"]))
                scale["command"] = cmd

        button_row = tk.Frame(toplevel)
        button_row.pack(fill="x", padx=8, pady=8)
        tk.Button(button_row, text="Reset to driver defaults", command=handle_reset).pack(side="left")
        tk.Button(button_row, text="Close", command=handle_close).pack(side="right")

        panel = {"toplevel": toplevel, "sliders": sliders, "labels": labels}
        self._panels[camera_id] = panel
        self._refresh_panel(session, camera_id)

    def _refresh_panel(self, session: "CameraSession", camera_id: str) -> None:
        panel = self._panels.get(camera_id)
        if panel is None:
            return
        for spec in session.CAMERA_PROP_SPECS:
            name = spec["name"]
            range_min, range_max = session.camera_prop_ranges.get(name, (0, int(spec["max"])))
            requested_raw = int(session.camera_prop_cache.get(name, spec["default"]))
            requested_display = min(range_max, max(range_min, requested_raw))
            reported = session.camera_prop_reported.get(name)
            reported_text = f"{reported:.1f}" if isinstance(reported, (int, float)) else "-"
            panel["labels"][name].config(text=f"req={requested_display}  actual={reported_text}")
            scale = panel["sliders"][name]
            if (float(scale.cget("from")), float(scale.cget("to"))) != (float(range_min), float(range_max)):
                # Reconfiguring `from_`/`to` on a Tk Scale silently clamps an
                # out-of-range current value AND fires `command` as a side
                # effect - detach it first so a range correction (e.g. the
                # static 0-100 fallback getting replaced by the real
                # hardware range once probed) never gets applied to the
                # camera as if the user had dragged the slider.
                cmd = scale["command"]
                scale["command"] = ""
                scale.config(from_=range_min, to=range_max)
                scale.set(requested_display)
                scale["command"] = cmd
        self._root.after(self.REFRESH_INTERVAL_MS, self._refresh_panel, session, camera_id)

    def _close_panel_on_tk_thread(self, camera_id: str) -> None:
        panel = self._panels.pop(camera_id, None)
        if panel is not None:
            try:
                panel["toplevel"].destroy()
            except Exception:
                pass

