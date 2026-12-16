# packaging-deployment

## Responsibility

描述 PyInstaller packaging、dist layout、SuperCarter publish integration。

## Public Surface

- `pyproject.toml`
- `uv.lock`
- `build_SuperEagleEye.ps1`
- `build_SuperEagleEye.bat`
- `SuperEagleEye.spec`
- `dist\SuperEagleEye_dist`

## Dependencies

- uv
- PyInstaller
- Python 3.12 (`pyproject.toml` requires `>=3.12,<3.13`)
- Python virtual environment managed by uv
- Generated gRPC Python files
- `camera_map.json`
- `version.json`

## Design Notes

- Python dependencies are declared in `pyproject.toml`.
- `uv.lock` is committed so packaging uses the same resolved dependency versions on each machine.
- Direct runtime/build dependencies are pinned to the versions that were already installed in the working Python 3.12 environment when uv was introduced:
  - `pyinstaller==6.19.0`
  - `opencv-python==4.13.0.92`
  - `grpcio==1.78.0`
  - `grpcio-tools==1.78.0`
  - `protobuf==6.33.6`
  - `comtypes==1.4.16`
  - `numpy==2.4.3`
  - `py7zr==1.1.3`
- `protobuf` and `grpcio-tools` are locked intentionally because generated files such as `SC_communication_gRPC_pb2.py` are sensitive to protobuf runtime/codegen compatibility.
- `build_SuperEagleEye.ps1` runs `uv sync --locked --python 3.12` before packaging and builds from the committed `SuperEagleEye.spec`.
- If `UV_CACHE_DIR` is not already set, the build script points uv cache to `.uv-cache` under the project root. This avoids permission issues on locked-down Windows accounts and the folder is ignored by git.
- `build_SuperEagleEye.bat` remains the stable Windows entry point and continues to call the PowerShell script.
- Packaging output 會被複製到固定 runtime folder：`dist\SuperEagleEye_dist`。
- Frozen runtime 的 `BASE_DIR` 以 executable folder 為準。
- Logs 在 frozen executable 旁的 `logs` folder。
- Runtime 啟動時仍會讀取 `camera_map.json` 與 `version.json`。
- Packaging keeps the PyInstaller executable name as `SuperEagleEye.exe`.
- Packaging also creates `dist\SuperEagleEye_dist.7z` through `py7zr`. The archive contains a top-level folder named `SuperEagleEye_dist`.
- （v1.4.0）`SuperEagleEye.py` 的邏輯已拆分進 `see_runtime/` 套件（見 `doc/detailed-design.md` 的模組總覽）。PyInstaller 的 `Analysis(['SuperEagleEye.py'])` 會靜態追蹤 import 自動收錄 `see_runtime.*` 底下所有模組，不需要在 `SuperEagleEye.spec` 或 `--hiddenimports` 額外列出；這點已透過實際跑一次完整 build 並檢查 `build\SuperEagleEye\xref-SuperEagleEye.html` 確認過。

## Build Commands

Run the batch file to package the runtime. It uses `uv` from PATH or installs it under `.uv-cache\build-tools` using the available `python.exe` and pip. On first use, uv can download Python 3.12 and the locked packages.

```powershell
.\build_SuperEagleEye.bat
```

Expected executable outputs under `dist\SuperEagleEye_dist`:

```text
SuperEagleEye.exe
```

Expected archive output under `dist`:

```text
SuperEagleEye_dist.7z
```

Expected top-level folder inside the archive:

```text
SuperEagleEye_dist\
```

The PowerShell script performs the locked environment sync and PyInstaller build:

```powershell
uv sync --locked --python 3.12
uv run --no-sync pyinstaller --noconfirm --clean --distpath build\__dist --workpath build SuperEagleEye.spec
```

When dependency versions intentionally change, update `pyproject.toml`, run `uv lock`, and commit both `pyproject.toml` and `uv.lock`.

## Build Workflow

`build_SuperEagleEye.bat` is the Windows entry point for manual builds:

1. Resolve the repository folder from `%~dp0`.
2. Verify `build_SuperEagleEye.ps1` exists beside the batch file.
3. Run the PowerShell script with `powershell.exe -NoProfile -ExecutionPolicy Bypass -File`.
4. Stop with an error if the PowerShell build fails.
5. Print the executable and archive paths.

`build_SuperEagleEye.ps1` performs the package build:

1. Read `version.json` and verify the runtime version is present.
2. Use the project's `.uv-cache` for the uv cache and managed Python installations unless these paths are already configured.
3. Locate uv and synchronize the Python 3.12 environment using `uv.lock`.
4. Run PyInstaller into `build\__dist\SuperEagleEye`.
5. Copy `version.json` and `camera_map.json` next to the executable.
6. Create a staged archive, then publish the runtime folder and archive under `dist`.

## Independent Test Strategy

- 執行 build script。
- 確認 packaged output 包含 `SuperEagleEye.exe`、proto generated files、camera map、version。
- 從 packaged folder 啟動並確認 log path。
- 透過 SuperCarter publish folder 啟動並確認 gRPC port。

## Minimal Tasks

- [x] 建立 `pyproject.toml`
- [x] 建立並提交 `uv.lock`
- [x] 改用 uv 管理 build environment
- [x] 建立 PowerShell build script
- [x] 建立 batch wrapper
- [x] 複製 dist 到 runtime folder
- [x] 產生固定 dist folder 與 7z archive
- [x] 最終 package 保留 `SuperEagleEye.exe`
- [ ] 增加 packaging smoke checklist


