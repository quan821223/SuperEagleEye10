# camera-manager

## Responsibility

負責 camera discovery、logical slot assignment、hot-plug monitor、session ownership。

## Source

`see_runtime/camera_manager.py`

## Public Surface

- `CameraManager.open_camera()`
- `CameraManager.close_camera()`
- `CameraManager.open_camera_panel()`
- `CameraManager.close_camera_panel()`
- `CameraManager.rescan_devices()`
- `CameraManager.refresh_cameras()`
- `CameraManager.swap_cameras()`
- `CameraManager.list_cameras()`
- `CameraManager.list_devices()`
- `CameraManager.shutdown()`

## Dependencies

- `CameraSession`
- `CameraControlsUI`（建構子必填參數，見 `doc/camera-controls-ui.md`）
- Windows PowerShell / CIM device query
- OpenCV probe
- `camera_map.json`

## Design Notes

- Discovery 使用 Windows device metadata 與 OpenCV probe 結合。
- Windows query timeout 不代表 camera disconnected。
- 查詢失敗時回退到最後一次成功 device list。
- Hot-plug monitor 對短暫 query failure 做 debounce。
- 預設相機啟動不只等待 `VideoCapture.isOpened()`，會等待首幀；`opened=True` 但 `has_frame=False` 代表 backend 已開啟但尚未取得實際畫面。
- 若啟動候選還有下一台，無 frame 的 session 會被關閉後嘗試下一台；若已經是最後一台 Windows/OpenCV 可見候選，保留 session 持續 retry，避免內建相機被關閉時預覽視窗一閃即關。
- Session ownership 由 manager 統一管理，避免同一 device_index 被兩個 session 同時打開。
- `open_camera_panel()`/`close_camera_panel()` 除了委派給 `session.open_controls_panel()`/`close_controls_panel()`，也會呼叫 `self.controls_ui.open_panel()`/`close_panel()` 實際開關 Tk 視窗；`close_camera()` 關掉整台相機時也會順便呼叫 `controls_ui.close_panel()`，避免留下孤兒視窗。

## Independent Test Strategy

- mock Windows query timeout，確認不立即清空 devices。
- mock descriptor count mismatch，確認只在 query healthy 時觸發 refresh。
- 測試 `swap_cameras()` 交換 logical binding。
- 測試 `open_camera_panel()`/`close_camera_panel()` 會同時委派到 session 跟 `controls_ui`。
- 測試 `close_camera()` 會連帶關閉該相機的面板。

## Minimal Tasks

- [x] 建立 logical slot model
- [x] 支援 device discovery
- [x] 支援 manual rescan
- [x] 支援 refresh cameras
- [x] 支援 hot-plug monitor
- [x] 支援 Windows query debounce
- [x] 支援 controls panel delegation
- [x] `open_camera_panel()`/`close_camera_panel()`/`close_camera()` 委派給 `CameraControlsUI`
- [ ] 增加 same-model dual camera 實機回歸測試
