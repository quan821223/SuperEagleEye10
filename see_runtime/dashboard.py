"""Local camera dashboard hosted by the existing Tk event loop."""

import logging
import time
from concurrent.futures import ThreadPoolExecutor
from tkinter import Toplevel, ttk

LOGGER = logging.getLogger("SuperEagleEye")


class CameraDashboard:
    CAMERA_ACTIONS = (
        ("開啟預覽", "OPEN_CAMERA"),
        ("關閉預覽", "CLOSE_CAMERA"),
        ("相機設定", "OPEN_CAMERA_PANEL"),
        ("拍照", "CAPTURE_SNAPSHOT"),
        ("開始錄影", "START_RECORD"),
        ("停止錄影", "STOP_RECORD"),
    )

    def __init__(self, root, router, open_version_info):
        self.router = router
        self.window = Toplevel(root)
        self.window.withdraw()
        self.window.title("SuperEagleEye｜相機控制")
        self.window.minsize(640, 390)
        self.window.protocol("WM_DELETE_WINDOW", self.window.withdraw)
        self.window.bind("<Escape>", lambda event: self.window.withdraw())

        content = ttk.Frame(self.window, padding=20)
        content.pack(fill="both", expand=True)
        heading = ttk.Frame(content)
        heading.pack(fill="x")
        ttk.Label(heading, text="相機控制", font=("Microsoft JhengHei UI", 18, "bold")).pack(side="left")
        ttk.Button(
            heading, text="版本資訊",
            command=lambda: open_version_info(router.runtime_info.get("version", "unknown")),
        ).pack(side="right")
        self.connection = ttk.Label(content, padding=(0, 4, 0, 14))
        self.connection.pack(anchor="w")

        self.table = ttk.Treeview(content, columns=("slot", "name", "status"), show="headings", selectmode="browse", height=4)
        for key, label, width in (("slot", "插槽", 85), ("name", "相機", 300), ("status", "狀態", 130)):
            self.table.heading(key, text=label, anchor="w")
            self.table.column(key, width=width, stretch=key == "name")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda event: self._update_buttons())

        actions = ttk.Frame(content, padding=(0, 12))
        actions.pack(fill="x")
        self.camera_buttons = {}
        for index, (label, command) in enumerate(self.CAMERA_ACTIONS):
            button = ttk.Button(
                actions, text=label,
                command=lambda label=label, command=command: self._run_camera_action(label, command),
            )
            button.grid(row=index // 3, column=index % 3, padx=(0, 6), pady=3, sticky="ew")
            self.camera_buttons[command] = button
        self.scan_button = ttk.Button(actions, text="重新掃描", command=lambda: self._run_action("重新掃描", "SCAN_DEVICES"))
        self.scan_button.grid(row=0, column=3, pady=3, sticky="ew")
        self.folder_button = ttk.Button(actions, text="開啟輸出資料夾", command=lambda: self._run_action("開啟輸出資料夾", "OPEN_OUTPUT_FOLDER"))
        self.folder_button.grid(row=1, column=3, pady=3, sticky="ew")
        for column in range(4):
            actions.columnconfigure(column, weight=1)
        self.feedback = ttk.Label(content, text="讀取相機狀態中…", wraplength=580, justify="left")
        self.feedback.pack(anchor="w", fill="x")
        self.feedback.bind("<Configure>", lambda event: self.feedback.configure(wraplength=max(1, event.width)))

        self.cameras = {}
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="camera-dashboard")
        self.refresh = None
        self.action = None
        self.next_refresh = 0.0
        self._update_buttons()
        self.tick = self.window.after(0, self._poll)

    def show(self):
        self.next_refresh = 0.0
        self.window.deiconify()
        self.window.lift()
        self.table.focus_set()

    def stop(self):
        self.window.after_cancel(self.tick)
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.window.destroy()

    def _run_action(self, label, command, camera_id="cam0"):
        if self.action is not None or not self.router.running:
            return
        self.feedback.configure(text=f"{label}中…")
        self.action = (label, self.worker.submit(self.router.execute, command, camera_id, source="gui"))
        self._update_buttons()

    def _run_camera_action(self, label, command):
        selected = self.table.selection()
        if selected:
            self._run_action(label, command, selected[0])

    def _poll(self):
        if self.action is not None and self.action[1].done():
            label, future = self.action
            self.action = None
            result = future.result()
            if result["success"]:
                path = result["payload"].get("snapshot_path") or result["payload"].get("actual_path")
                self.feedback.configure(text=f"{label}完成\n{path}" if path else f"{label}完成")
            else:
                self.feedback.configure(text=f"{label}失敗 · {result['message']}")
            self.next_refresh = 0.0
            self._update_buttons()

        if self.refresh is not None and self.refresh.done():
            try:
                self._render(self.refresh.result())
            except Exception:
                LOGGER.debug("dashboard_status_refresh_failed", exc_info=True)
                if not self.cameras and self.action is None:
                    self.feedback.configure(text="暫時無法讀取相機狀態，正在重試。")
            finally:
                self.refresh = None

        if self.window.state() != "withdrawn" and self.router.running:
            state = "已連線" if self.router.connection_state == "connected" else "等待連線"
            self.connection.configure(text=f"控制端 {state}")
            if self.action is None and self.refresh is None and time.monotonic() >= self.next_refresh:
                self.refresh = self.worker.submit(self.router.camera_manager.dashboard_cameras)
                self.next_refresh = time.monotonic() + 1
        self.tick = self.window.after(100, self._poll)

    def _render(self, cameras):
        first_load = not self.cameras
        self.cameras = {camera["camera_id"]: camera for camera in cameras}
        for camera_id in self.table.get_children():
            if camera_id not in self.cameras:
                self.table.delete(camera_id)
        for camera_id, camera in self.cameras.items():
            if camera["recording"]:
                status = "錄影中"
            elif camera["opened"]:
                status = "預覽中" if camera.get("has_frame") else "等待畫面"
            else:
                status = "未開啟" if camera["connected"] else "未連接"
            values = (camera_id, camera["friendly_name"], status)
            if self.table.exists(camera_id):
                self.table.item(camera_id, values=values)
            else:
                self.table.insert("", "end", iid=camera_id, values=values)
        if first_load and cameras:
            first_camera = next((camera for camera in cameras if camera["connected"]), cameras[0])
            self.table.selection_set(first_camera["camera_id"])
            self.table.focus(first_camera["camera_id"])
            if self.action is None and self.feedback.cget("text") in {"讀取相機狀態中…", "暫時無法讀取相機狀態，正在重試。"}:
                self.feedback.configure(text="選擇相機後即可操作。")
        self._update_buttons()

    def _update_buttons(self):
        selected = self.table.selection()
        camera = self.cameras.get(selected[0], {}) if selected else {}
        connected = camera.get("connected", False)
        opened = camera.get("opened", False)
        has_frame = camera.get("has_frame", False)
        recording = camera.get("recording", False)
        enabled = {
            "OPEN_CAMERA": connected and not opened,
            "CLOSE_CAMERA": opened and not recording,
            "OPEN_CAMERA_PANEL": opened,
            "CAPTURE_SNAPSHOT": opened and has_frame,
            "START_RECORD": opened and has_frame and not recording,
            "STOP_RECORD": recording,
        }
        idle = self.action is None and self.router.running
        for command, button in self.camera_buttons.items():
            button.configure(state="normal" if idle and enabled[command] else "disabled")
        for button in (self.scan_button, self.folder_button):
            button.configure(state="normal" if idle else "disabled")
