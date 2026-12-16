# SEE Deployment

This document describes how `SEE` is deployed with `SuperCarter`.

## 1. Build the runtime

This is the default deployment path for release builds.

Flow:
1. Run `build_SuperEagleEye.bat` in the repository root.
2. The build creates `dist\SuperEagleEye_dist` and `dist\SuperEagleEye_dist.7z`. The archive contains the same runtime folder.

Relevant files:
- `build_SuperEagleEye.ps1`
- `SuperEagleEye.py`
- `SuperCarter.csproj`

## 2. Deploy to SuperCarter

For a build or publish, put the complete `SuperEagleEye_dist` folder under `tools` beside `SuperCarter.csproj`. The project copies its contents into `dist\SuperEagleEye_dist` under the application output folder.

To update an existing installation, close SuperCarter and its camera runtime, then replace the `dist\SuperEagleEye_dist` folder beside the installed SuperCarter executable. Keep `SuperEagleEye.exe`, `_internal`, `version.json`, and `camera_map.json` together. If the installation has a customized camera map, save it before updating.

After restarting SuperCarter, check the new `runtime_version` and `base_dir` values. In the SEE terminal, enter `GUI` to open the camera dashboard.

## 3. Development Run

For local development, run SEE directly from Python:

```bash
python SuperEagleEye.py --frame_width 640 --frame_height 480 --frame_rate 20 --recording_duration 60 --max_foldersize 10 --save_path ./videos
```

This is for development and debugging, not the standard release deployment path.

## Runtime Resolution Order

`SuperCarter` resolves SEE relative to its own application folder at `dist\SuperEagleEye_dist\SuperEagleEye.exe`.

## Shared Secret

SEE shared secret location:

```text
%LOCALAPPDATA%\SEE\runtime\SuperEagleEye.secret
```

## Version Compatibility

SEE compatibility is defined by `version.json`.

Current fields:
- `runtime_name`
- `version`
- `min_see_version`

