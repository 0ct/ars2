$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$packageName = "ars2-windows-x86_64"
$dist = Join-Path $root "dist"
$package = Join-Path $dist $packageName
$cargo = if (Get-Command cargo -ErrorAction SilentlyContinue) {
    "cargo"
} else {
    Join-Path $env:USERPROFILE ".cargo\bin\cargo.exe"
}
if (-not (Test-Path $cargo) -and $cargo -ne "cargo") {
    throw "cargo was not found; install Rust with rustup first"
}

$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-gnullvm"

Push-Location $root
try {
    & $cargo fmt --check
    if ($LASTEXITCODE -ne 0) { throw "cargo fmt failed" }
    & $cargo clippy --all-targets -- -D warnings
    if ($LASTEXITCODE -ne 0) { throw "cargo clippy failed" }
    & $cargo test
    if ($LASTEXITCODE -ne 0) { throw "cargo test failed" }
    & $cargo build --release
    if ($LASTEXITCODE -ne 0) { throw "cargo build failed" }

    New-Item -ItemType Directory -Force -Path $package | Out-Null
    $executable = Join-Path $root "target\release\ars2.exe"
    Copy-Item $executable (Join-Path $package "ars2.exe") -Force
    Copy-Item (Join-Path $root "README.md") (Join-Path $package "README.md") -Force

    $sums = @("ars2.exe", "README.md") | ForEach-Object {
        $hash = Get-FileHash (Join-Path $package $_) -Algorithm SHA256
        "$($hash.Hash.ToLowerInvariant())  $_"
    }
    [System.IO.File]::WriteAllLines((Join-Path $package "SHA256SUMS"), $sums, [System.Text.UTF8Encoding]::new($false))

    $archive = Join-Path $dist "$packageName.zip"
    Compress-Archive -Path (Join-Path $package "*") -DestinationPath $archive -Force
    $archiveHash = Get-FileHash $archive -Algorithm SHA256
    [System.IO.File]::WriteAllText(
        "$archive.sha256",
        "$($archiveHash.Hash.ToLowerInvariant())  $packageName.zip`n",
        [System.Text.UTF8Encoding]::new($false)
    )

    & (Join-Path $package "ars2.exe") --version
    if ($LASTEXITCODE -ne 0) { throw "packaged executable failed" }
    Write-Output "Package: $archive"
}
finally {
    Pop-Location
}
