$ErrorActionPreference = 'Stop'

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Src = Join-Path $ScriptDir '.agents\plugins\thinking-flow'
$Dest = Join-Path $env:USERPROFILE '.gemini\config\plugins\thinking-flow'
$PyExe = Join-Path $Dest 'runtime\python\python.exe'

if (-not (Test-Path $Src)) {
    throw "Plugin source not found at $Src"
}

if (-not (Test-Path $Dest)) {
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
}

# Remove all previous plugin files while preserving runtime\python
Get-ChildItem -Path $Dest -Force | Where-Object { $_.Name -ne 'runtime' } | ForEach-Object {
    Remove-Item -Path $_.FullName -Recurse -Force
}

# Copy Thinking Flow v4 plugin files
Get-ChildItem -Path $Src -Force | ForEach-Object {
    $target = Join-Path $Dest $_.Name
    Copy-Item -Path $_.FullName -Destination $target -Recurse -Force
}

# Write Windows hooks.json with zero-PreToolUse PreInvocation + single-shot Stop hook
$HooksJson = @'
{
  "thinking-flow": {
    "enabled": true,
    "PreInvocation": [
      {
        "type": "command",
        "command": "runtime\\python\\python.exe -X utf8 .\\scripts\\pre_invocation_hook.py",
        "timeout": 5
      }
    ],
    "Stop": [
      {
        "type": "command",
        "command": "runtime\\python\\python.exe -X utf8 .\\scripts\\stop_review_hook.py",
        "timeout": 5
      }
    ]
  }
}
'@

$HooksPath = Join-Path $Dest 'hooks.json'
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($HooksPath, $HooksJson.TrimStart() + "`n", $Utf8NoBom)

Write-Host "Installed thinking-flow v4 plugin to: $Dest"

if (-not (Test-Path $PyExe)) {
    throw "Bundled Python runtime not found at $PyExe"
}

Write-Host "Running v4 verification tests with bundled Python..."
& $PyExe -X utf8 (Join-Path $Dest 'tests\run_tests.py')
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
