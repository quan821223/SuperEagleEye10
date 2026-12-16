$ErrorActionPreference = "Stop"

function Invoke-Step {
    param([scriptblock]$Command, [string]$ErrorMessage)
    & $Command
    if ($LASTEXITCODE -ne 0) {
        throw "$ErrorMessage (exit code: $LASTEXITCODE)"
    }
}

$root = $PSScriptRoot
$buildRoot = Join-Path $root "build"
$tempDistRoot = Join-Path $buildRoot "__dist"
$distRoot = Join-Path $root "dist"
$distName = "SuperEagleEye_dist"
$publishRuntimeRoot = Join-Path $distRoot $distName
$archivePath = Join-Path $distRoot "$distName.7z"
$versionPath = Join-Path $root "version.json"
if ([string]::IsNullOrWhiteSpace((Get-Content -Raw -LiteralPath $versionPath | ConvertFrom-Json).version)) {
    throw "version.json does not contain a valid version."
}

$localCache = Join-Path $root ".uv-cache"
if (-not $env:UV_CACHE_DIR) {
    $env:UV_CACHE_DIR = $localCache
}
if (-not $env:UV_PYTHON_INSTALL_DIR) {
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $localCache "python"
}

$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if ($uv) {
    $uvPath = $uv.Source
} else {
    $uvTools = Join-Path $localCache "build-tools"
    $uvPath = Join-Path $uvTools "bin\uv.exe"
    if (-not (Test-Path -LiteralPath $uvPath -PathType Leaf)) {
        $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $python) {
            throw "Install uv and add it to PATH, or add a working Python with pip to PATH."
        }
        Invoke-Step -Command { & $python.Source -m pip install --no-cache-dir --target $uvTools uv } `
            -ErrorMessage "Failed to install uv in .uv-cache\build-tools"
        if (-not (Test-Path -LiteralPath $uvPath -PathType Leaf)) {
            throw "uv was installed but its executable was not found at $uvPath."
        }
    }
}

Push-Location -LiteralPath $root
try {
    Invoke-Step -Command { & $uvPath sync --locked --python 3.12 } `
        -ErrorMessage "Failed to synchronize the locked Python 3.12 environment"
    Invoke-Step -Command {
        & $uvPath run --no-sync pyinstaller --noconfirm --clean --distpath $tempDistRoot --workpath $buildRoot SuperEagleEye.spec
    } -ErrorMessage "PyInstaller build failed"

    $tempRuntimeRoot = Join-Path $tempDistRoot "SuperEagleEye"
    $tempExePath = Join-Path $tempRuntimeRoot "SuperEagleEye.exe"
    if (-not (Test-Path -LiteralPath $tempExePath -PathType Leaf)) {
        throw "PyInstaller did not produce $tempExePath."
    }

    Copy-Item -LiteralPath $versionPath, (Join-Path $root "camera_map.json") -Destination $tempRuntimeRoot -Force
    $stagedArchive = Join-Path $buildRoot "$distName.7z"
    Invoke-Step -Command {
        & $uvPath run --no-sync python -c "import sys; import py7zr; z = py7zr.SevenZipFile(sys.argv[1], 'w', filters=[{'id': py7zr.FILTER_COPY}]); z.writeall(sys.argv[2], arcname=sys.argv[3]); z.close()" $stagedArchive $tempRuntimeRoot $distName
    } -ErrorMessage "Failed to create 7z package"

    foreach ($directory in @($distRoot, $publishRuntimeRoot)) {
        if ((Test-Path -LiteralPath $directory) -and
            ((Get-Item -LiteralPath $directory -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Build output directory must not be a junction or symlink: $directory"
        }
    }
    New-Item -ItemType Directory -Path $distRoot -Force | Out-Null
    if (Test-Path -LiteralPath $publishRuntimeRoot) {
        $resolvedPublishRoot = (Resolve-Path -LiteralPath $publishRuntimeRoot).Path
        if ($resolvedPublishRoot -ne $publishRuntimeRoot) {
            throw "Unexpected build output directory: $resolvedPublishRoot"
        }
        Remove-Item -LiteralPath $resolvedPublishRoot -Recurse -Force
    }
    Copy-Item -LiteralPath $tempRuntimeRoot -Destination $publishRuntimeRoot -Recurse
    Copy-Item -LiteralPath $stagedArchive -Destination $archivePath -Force
}
finally {
    Pop-Location
}
