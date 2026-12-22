[CmdletBinding()]
param([switch]$SmokeOnly)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$exe = Join-Path $root 'AMC Python.exe'
$hashes = @{}
foreach ($line in Get-Content -LiteralPath (Join-Path $root 'SHA256SUMS')) {
    if ($line -notmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid checksum manifest.' }
    $expected = $Matches[1]
    $name = $Matches[2]
    $parts = $name.Split('/')
    if ($name -match '[\\:]' -or ($parts | Where-Object { $_ -in '', '.', '..' }) -or
        $hashes.ContainsKey($name)) {
        throw "Invalid checksum entry: $name"
    }
    $path = Join-Path $root $name
    if (!(Test-Path -LiteralPath $path -PathType Leaf)) { throw "Missing kit file: $name" }
    $actual = (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash
    if ($actual -ne $expected) { throw "Kit file hash mismatch: $name" }
    $hashes[$name] = $actual
}
foreach ($name in @('AMC Python.exe', 'Checklist.md', 'Fixtures/Legacy.amc')) {
    if (!$hashes.ContainsKey($name)) { throw "Missing checksum entry: $name" }
}
$actual = $hashes['AMC Python.exe']

$folder = Join-Path $root ("Run " + [guid]::NewGuid().ToString('N'))
$smoke = Join-Path $folder 'Smoke'
$profilePath = Join-Path $folder 'Profile'
New-Item -ItemType Directory -Path $folder, $smoke, $profilePath | Out-Null
Copy-Item -LiteralPath (Join-Path $root 'Fixtures') -Destination $folder -Recurse
Copy-Item -LiteralPath (Join-Path $root 'Checklist.md') -Destination $folder
$oldConfig = $env:AMC_PYTHON_CONFIG_DIR
try {
    $env:AMC_PYTHON_CONFIG_DIR = $profilePath
    $info = Join-Path $folder 'Result.txt'
    @("SHA256 $actual", "Windows $([Environment]::OSVersion.Version)", "UTC $([DateTime]::UtcNow.ToString('o'))") | Set-Content -LiteralPath $info
    $process = Start-Process -FilePath $exe -WorkingDirectory $folder -ArgumentList @('--package-smoke-test', ('"' + $smoke + '"')) -PassThru -Wait
    if ($process.ExitCode -ne 0 -or !(Test-Path -LiteralPath (Join-Path $smoke 'desktop-smoke.ok'))) {
        throw "Smoke test failed. Inspect $smoke"
    }
    Add-Content -LiteralPath $info -Value 'Packaged smoke test passed'
    Write-Output "Results and checklist in $folder"
    if (!$SmokeOnly) {
        1..2 | ForEach-Object {
            Write-Output "Launch $_ of 2. Follow the checklist and close the app to continue."
            $process = Start-Process -FilePath $exe -WorkingDirectory $folder -PassThru -Wait
            if ($process.ExitCode -ne 0) { throw "Launch $_ exited with $($process.ExitCode)" }
            Add-Content -LiteralPath $info -Value "Launch $_ exited normally"
        }
    }
} finally {
    $env:AMC_PYTHON_CONFIG_DIR = $oldConfig
}
