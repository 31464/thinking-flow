$ErrorActionPreference = 'Stop'

$Version = '6.2.0'
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Src = Join-Path $ScriptDir '.agents\plugins\thinking-flow'
$ConfigDir = Join-Path $env:USERPROFILE '.gemini\config'
$Dest = Join-Path $ConfigDir 'plugins\thinking-flow'
$SkillDir = Join-Path $env:USERPROFILE '.gemini\skills\thinking-flow'
$PyExe = Join-Path $Dest 'runtime\python\python.exe'
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

if (-not (Test-Path $Src)) {
    throw "Plugin source not found at $Src"
}

if (-not (Test-Path $ConfigDir)) {
    New-Item -ItemType Directory -Path $ConfigDir -Force | Out-Null
}

# Sync global GEMINI.md (single source of truth for Thinking Flow v6.2.0 routing)
$GeminiSrc = Join-Path $ScriptDir 'GEMINI.md'
$GeminiDest = Join-Path $ConfigDir 'GEMINI.md'
if (Test-Path $GeminiSrc) {
    $SrcText = [System.IO.File]::ReadAllText($GeminiSrc, $Utf8NoBom).Replace("`r`n", "`n")
    if (Test-Path $GeminiDest) {
        $DstText = [System.IO.File]::ReadAllText($GeminiDest, $Utf8NoBom).Replace("`r`n", "`n")
        if ($DstText -ne $SrcText) {
            Copy-Item -Path $GeminiDest -Destination ($GeminiDest + '.bak') -Force
        }
    }
    [System.IO.File]::WriteAllText($GeminiDest, $SrcText, $Utf8NoBom)
    Write-Host "Synced global GEMINI.md to: $GeminiDest"
}

if (-not (Test-Path $Dest)) {
    New-Item -ItemType Directory -Path $Dest -Force | Out-Null
}

# Remove all previous plugin files while preserving runtime\python
Get-ChildItem -Path $Dest -Force | Where-Object { $_.Name -ne 'runtime' } | ForEach-Object {
    Remove-Item -Path $_.FullName -Recurse -Force
}

# Copy Thinking Flow v6.2.0 plugin files
Get-ChildItem -Path $Src -Force | ForEach-Object {
    $target = Join-Path $Dest $_.Name
    Copy-Item -Path $_.FullName -Destination $target -Recurse -Force
}

# Write Windows hooks.json (plugin-only, never duplicate in ~/.gemini/config/hooks.json)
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
[System.IO.File]::WriteAllText($HooksPath, $HooksJson.TrimStart().Replace("`r`n", "`n") + "`n", $Utf8NoBom)

# Keep existing personal skill mirror in sync to prevent cross-version tf_gate drift
if (Test-Path $SkillDir) {
    $SkillScripts = Join-Path $SkillDir 'scripts'
    Copy-Item -Path (Join-Path $Src 'skills\thinking-flow\SKILL.md') -Destination (Join-Path $SkillDir 'SKILL.md') -Force
    if (Test-Path $SkillScripts) {
        Remove-Item -Path $SkillScripts -Recurse -Force
    }
    New-Item -ItemType Directory -Path $SkillScripts -Force | Out-Null
    Copy-Item -Path (Join-Path $Src 'scripts\*.py') -Destination $SkillScripts -Force
    Copy-Item -Path (Join-Path $Src 'plugin.json') -Destination (Join-Path $SkillScripts 'plugin.json') -Force
    Copy-Item -Path (Join-Path $Src 'hooks.json') -Destination (Join-Path $SkillScripts 'hooks.json') -Force
    Write-Host "Synced existing skill directory: $SkillDir"
}

Write-Host "Installed thinking-flow v$Version plugin to: $Dest"

if (-not (Test-Path $PyExe)) {
    throw "Bundled Python runtime not found at $PyExe"
}

Write-Host "Running v$Version verification tests with bundled Python..."
& $PyExe -X utf8 (Join-Path $Dest 'tests\run_tests.py')
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
