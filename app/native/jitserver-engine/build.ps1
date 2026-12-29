$ErrorActionPreference = 'Stop'
$jitRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..\..')).Path
$env:CARGO_HOME = Join-Path $jitRoot 'build\cargo-home'
$env:CARGO_TARGET_DIR = Join-Path $jitRoot 'build\jitserver-target'
$env:CARGO_PROFILE_RELEASE_STRIP = 'symbols'
$env:CARGO_ENCODED_RUSTFLAGS = "--remap-path-prefix=$env:USERPROFILE=/build" + [char]31 + "--remap-path-prefix=$($env:USERPROFILE.Replace('\','/'))=/build"
$jitCargo = Join-Path $env:USERPROFILE '.cargo\bin\cargo.exe'
if (!(Test-Path -LiteralPath $jitCargo)) { $jitCargo = (Get-Command cargo -ErrorAction Stop).Source }
$jitVswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $jitVswhere) {
    $jitVsPath = & $jitVswhere -products '*' -latest -property installationPath
    if (!$jitVsPath) { $jitVsPath = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\2022\BuildTools' }
    $jitCmake = Join-Path $jitVsPath 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
    if (Test-Path -LiteralPath $jitCmake) { $env:CMAKE = $jitCmake }
}
& $jitCargo build --release --locked --manifest-path (Join-Path $PSScriptRoot 'Cargo.toml')
if ($LASTEXITCODE -ne 0) { throw 'JITserver core build failed' }
New-Item -ItemType Directory -Path (Join-Path $jitRoot 'bin') -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $env:CARGO_TARGET_DIR 'release\jitguide-jitserver-engine.exe') -Destination (Join-Path $jitRoot 'bin\jitguide-jitserver-engine.exe')
Get-FileHash -LiteralPath (Join-Path $jitRoot 'bin\jitguide-jitserver-engine.exe') -Algorithm SHA256
