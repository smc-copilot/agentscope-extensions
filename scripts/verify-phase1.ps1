<#
.SYNOPSIS
    One-command local verification for PRD-01 V1.1 (Phase 1 remediation).

.DESCRIPTION
    Runs the gates that can be checked on a developer machine and records what
    actually ran into
    deliverables/phase-01/remediation-v1.1/evidence/summary.json.

    The composed governance console is built by patching a locked AgentScope
    web host, so a native checkout at the locked commit is a prerequisite for
    the console steps rather than an optional extra. The script resolves it
    from -NativeRepo, $env:ASEXT_NATIVE_REPO, or the usual sibling layouts, and
    stops if the locked commit is not there: a console build against some other
    commit is not evidence about this one.

    Every step's output is kept under evidence/logs/, and the exit code is
    non-zero if any step failed, so this is usable as a pre-push gate.

.PARAMETER NativeRepo
    Path to the smc-copilot/agentscope checkout. Must contain the locked
    commit from packages/console/native-host/lock.json.

.PARAMETER Build
    Also run `npm run governance:build` (pnpm install + native build + composed
    build). Slow, and writes packages/console/dist-governance.

.PARAMETER E2E
    Also run `npm run governance:e2e` (Playwright against the composed dist).
    Requires an existing dist — combine with -Build, or build beforehand.

.PARAMETER SkipPythonBuild
    Skip `python -m build` (sdist/wheel), which is the slowest Python step.

.EXAMPLE
    pwsh -File scripts/verify-phase1.ps1 -NativeRepo ..\agentscope

.EXAMPLE
    pwsh -File scripts/verify-phase1.ps1 -Build -E2E
#>
[CmdletBinding()]
param(
    [string]$NativeRepo,
    [switch]$Build,
    [switch]$E2E,
    [switch]$SkipPythonBuild,
    [string]$Python = 'python',
    [string]$OutputRoot
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Continue'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$ConsoleRoot = Join-Path $RepoRoot 'packages/console'
$E2ERoot = Join-Path $RepoRoot 'tests/e2e'
$LockPath = Join-Path $ConsoleRoot 'native-host/lock.json'
if (-not $OutputRoot) {
    $OutputRoot = Join-Path $RepoRoot 'deliverables/phase-01/remediation-v1.1/evidence'
}

function Write-Head($message) { Write-Host "`n=== $message" -ForegroundColor Cyan }
function Write-Note($message) { Write-Host "    $message" -ForegroundColor DarkGray }
function Write-Fail($message) { Write-Host "    $message" -ForegroundColor Red }

function Get-ToolVersion {
    param([string]$Command, [string[]]$Arguments)
    $resolved = Get-Command $Command -ErrorAction SilentlyContinue
    if (-not $resolved) { return $null }
    try {
        $output = & $Command @Arguments 2>&1 | Out-String
        return ($output -split "`n" | Where-Object { $_.Trim() } | Select-Object -First 1).Trim()
    }
    catch { return 'unknown' }
}

# --- native repo resolution -------------------------------------------------

if (-not (Test-Path $LockPath)) {
    Write-Fail "missing $LockPath"
    exit 2
}
$lock = Get-Content $LockPath -Raw | ConvertFrom-Json
$lockedSha = $lock.native_sha

function Resolve-NativeRepo {
    param([string]$Explicit, [string]$Sha)
    $candidates = @()
    if ($Explicit) { $candidates += $Explicit }
    if ($env:ASEXT_NATIVE_REPO) { $candidates += $env:ASEXT_NATIVE_REPO }
    $candidates += (Join-Path $RepoRoot '../agentscope')
    $candidates += (Join-Path $RepoRoot '../../agentscope')
    if ($env:AGENTSCOPE_REPO) { $candidates += $env:AGENTSCOPE_REPO }

    foreach ($candidate in $candidates) {
        if (-not $candidate) { continue }
        if (-not (Test-Path $candidate)) { continue }
        $full = (Resolve-Path $candidate).Path
        # rev-parse on the commit itself: a repo that has the branch but not
        # this commit is the exact case that must not silently pass.
        & git -C $full rev-parse --verify --quiet "$Sha^{commit}" > $null 2>&1
        if ($LASTEXITCODE -eq 0) { return $full }
        Write-Note "skipping ${full}: locked commit not present"
    }
    return $null
}

Write-Head "PRD-01 V1.1 verification"
$native = Resolve-NativeRepo -Explicit $NativeRepo -Sha $lockedSha
if (-not $native) {
    Write-Fail "AgentScope checkout with locked commit $lockedSha not found."
    Write-Fail 'Pass -NativeRepo <path> or set $env:ASEXT_NATIVE_REPO.'
    Write-Fail 'The console steps compose that exact commit; any other commit is not evidence about it.'
    exit 2
}
$nativeFrontendSrc = Join-Path $native 'examples/web_ui/frontend/src'
Write-Note "native repo   $native"
Write-Note "locked commit $lockedSha"

$env:ASEXT_NATIVE_REPO = $native
$env:AS_NATIVE_FRONTEND_SRC = $nativeFrontendSrc

$logDir = Join-Path $OutputRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

# --- step runner ------------------------------------------------------------

$script:Steps = @()

function Invoke-Step {
    param(
        [Parameter(Mandatory)][string]$Id,
        [Parameter(Mandatory)][string]$Name,
        [Parameter(Mandatory)][string]$Command,
        [string[]]$Arguments = @(),
        [string]$WorkingDirectory = $RepoRoot,
        [string]$SkipReason
    )

    $logPath = Join-Path $logDir "$Id.log"
    $rendered = (@($Command) + $Arguments) -join ' '

    if ($SkipReason) {
        Write-Head "$Name  [skipped]"
        Write-Note $SkipReason
        $script:Steps += [ordered]@{
            id = $Id; name = $Name; command = $rendered
            cwd = (Resolve-Path $WorkingDirectory).Path
            status = 'skipped'; exit_code = $null; duration_seconds = 0
            started_at = $null; log = $null; skip_reason = $SkipReason
        }
        return
    }

    Write-Head $Name
    Write-Note $rendered
    $startedAt = (Get-Date).ToUniversalTime().ToString('o')
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    Push-Location $WorkingDirectory
    try {
        & $Command @Arguments 2>&1 | Tee-Object -FilePath $logPath | Out-Host
        $exitCode = $LASTEXITCODE
    }
    catch {
        $_ | Out-String | Set-Content -Path $logPath
        Write-Fail ($_ | Out-String)
        $exitCode = 127
    }
    finally {
        Pop-Location
        $watch.Stop()
    }
    if ($null -eq $exitCode) { $exitCode = 0 }

    $status = if ($exitCode -eq 0) { 'passed' } else { 'failed' }
    if ($status -eq 'passed') {
        Write-Host "    passed in $([math]::Round($watch.Elapsed.TotalSeconds,1))s" -ForegroundColor Green
    }
    else {
        Write-Fail "failed with exit code $exitCode (log: $logPath)"
    }

    $script:Steps += [ordered]@{
        id = $Id; name = $Name; command = $rendered
        cwd = (Resolve-Path $WorkingDirectory).Path
        status = $status; exit_code = $exitCode
        duration_seconds = [math]::Round($watch.Elapsed.TotalSeconds, 2)
        started_at = $startedAt
        log = $logPath
        skip_reason = $null
    }
}

# --- Python gates -----------------------------------------------------------

Invoke-Step -Id 'ruff-check' -Name 'Ruff lint' `
    -Command 'ruff' -Arguments @('check', 'packages/python/src', 'tests')

Invoke-Step -Id 'ruff-format' -Name 'Ruff format check' `
    -Command 'ruff' -Arguments @('format', '--check', 'packages/python/src', 'tests')

Invoke-Step -Id 'pytest-unit' -Name 'Unit tests' `
    -Command $Python -Arguments @(
        '-m', 'pytest', 'tests/unit',
        "--junitxml=$(Join-Path $OutputRoot 'junit-unit.xml')"
    )

Invoke-Step -Id 'openapi-contract' -Name 'OpenAPI contract' `
    -Command $Python -Arguments @('scripts/check_openapi.py')

Invoke-Step -Id 'python-build' -Name 'Python sdist + wheel' `
    -Command $Python -Arguments @('-m', 'build') `
    -SkipReason $(if ($SkipPythonBuild) { '-SkipPythonBuild was passed' } else { $null })

# --- Console gates ----------------------------------------------------------

$consoleModules = Join-Path $ConsoleRoot 'node_modules'
$consoleSkip = if (-not (Test-Path $consoleModules)) {
    "packages/console/node_modules is missing - run 'npm install' in packages/console"
} else { $null }

Invoke-Step -Id 'console-unit' -Name 'Console governance unit tests' `
    -Command 'npm' -Arguments @('run', 'governance:test') `
    -WorkingDirectory $ConsoleRoot -SkipReason $consoleSkip

Invoke-Step -Id 'console-prepare' -Name 'Compose locked native host (prepare)' `
    -Command 'npm' -Arguments @('run', 'governance:prepare') `
    -WorkingDirectory $ConsoleRoot -SkipReason $consoleSkip

# Negative control: a broken anchor must stop the composition, leave the
# native working tree untouched, and leave the previous dist manifest alone.
Invoke-Step -Id 'console-prepare-guard' -Name 'Composition guard (prepare.test)' `
    -Command 'npm' -Arguments @('run', 'governance:prepare:test') `
    -WorkingDirectory $ConsoleRoot -SkipReason $consoleSkip

$buildSkip = if ($consoleSkip) { $consoleSkip } elseif (-not $Build) {
    '-Build was not passed'
} else { $null }

Invoke-Step -Id 'console-build' -Name 'Composed governance build' `
    -Command 'npm' -Arguments @('run', 'governance:build') `
    -WorkingDirectory $ConsoleRoot -SkipReason $buildSkip

# --- E2E --------------------------------------------------------------------

$e2eModules = Join-Path $E2ERoot 'node_modules'
$typecheckSkip = if (-not (Test-Path $e2eModules)) {
    "tests/e2e/node_modules is missing - run 'npm install' in tests/e2e"
} else { $null }

Invoke-Step -Id 'e2e-typecheck' -Name 'E2E spec typecheck' `
    -Command 'npm' -Arguments @('run', 'typecheck') `
    -WorkingDirectory $E2ERoot -SkipReason $typecheckSkip

$distPath = Join-Path $ConsoleRoot 'dist-governance'
$e2eSkip = if (-not $E2E) {
    '-E2E was not passed'
}
elseif (-not (Test-Path (Join-Path $distPath 'index.html'))) {
    "no composed dist at $distPath - run with -Build, or build it first"
}
elseif (-not (Test-Path (Join-Path $E2ERoot 'node_modules/@playwright/test'))) {
    "Playwright is not installed - run 'npm install && npx playwright install chromium' in tests/e2e"
}
else { $null }

Invoke-Step -Id 'governance-e2e' -Name 'Governance E2E (Playwright)' `
    -Command 'npm' -Arguments @('run', 'governance:e2e') `
    -WorkingDirectory $ConsoleRoot -SkipReason $e2eSkip

# --- summary ----------------------------------------------------------------

$passed = @($script:Steps | Where-Object { $_.status -eq 'passed' }).Count
$failed = @($script:Steps | Where-Object { $_.status -eq 'failed' }).Count
$skipped = @($script:Steps | Where-Object { $_.status -eq 'skipped' }).Count

$branch = (& git -C $RepoRoot rev-parse --abbrev-ref HEAD 2>$null)
$commit = (& git -C $RepoRoot rev-parse HEAD 2>$null)
$dirty = [bool]((& git -C $RepoRoot status --porcelain 2>$null) | Select-Object -First 1)

$summary = [ordered]@{
    schema = 'asext.verify-phase1/1'
    prd = 'PRD-01 V1.1 (Phase 1 remediation)'
    generated_at = (Get-Date).ToUniversalTime().ToString('o')
    repo = [ordered]@{
        root = $RepoRoot
        branch = $branch
        commit = $commit
        # A dirty tree is recorded, not refused: local verification is
        # normally run on work in progress.
        dirty = $dirty
    }
    native = [ordered]@{
        repo = $native
        locked_sha = $lockedSha
        lockfile_sha256 = $lock.lockfile_sha256
        frontend_src = $nativeFrontendSrc
    }
    options = [ordered]@{
        build = [bool]$Build
        e2e = [bool]$E2E
        python_build = -not [bool]$SkipPythonBuild
    }
    tools = [ordered]@{
        powershell = $PSVersionTable.PSVersion.ToString()
        python = Get-ToolVersion -Command $Python -Arguments @('--version')
        ruff = Get-ToolVersion -Command 'ruff' -Arguments @('--version')
        node = Get-ToolVersion -Command 'node' -Arguments @('--version')
        npm = Get-ToolVersion -Command 'npm' -Arguments @('--version')
        pnpm = Get-ToolVersion -Command 'pnpm' -Arguments @('--version')
    }
    steps = @($script:Steps)
    totals = [ordered]@{ passed = $passed; failed = $failed; skipped = $skipped }
    verdict = $(if ($failed -gt 0) { 'FAIL' } else { 'PASS' })
}

$summaryPath = Join-Path $OutputRoot 'summary.json'
# No BOM: the file is read back by CI and by scripts that expect plain JSON.
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText(
    $summaryPath,
    ($summary | ConvertTo-Json -Depth 8),
    $utf8NoBom
)

Write-Head 'Summary'
foreach ($step in $script:Steps) {
    $mark = switch ($step.status) {
        'passed' { 'PASS' }
        'failed' { 'FAIL' }
        default { 'SKIP' }
    }
    $suffix = if ($step.skip_reason) { " - $($step.skip_reason)" } else { '' }
    Write-Host ("  {0,-5} {1}{2}" -f $mark, $step.name, $suffix)
}
Write-Host "`n  verdict: $($summary.verdict)  (passed $passed / failed $failed / skipped $skipped)"
Write-Host "  summary: $summaryPath"

if ($failed -gt 0) { exit 1 }
exit 0
