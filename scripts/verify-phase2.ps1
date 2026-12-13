# Phase 2 local gate. Reuses the Phase 1 verifier, then the Phase 2 unit slice.
param(
    [string]$NativeRepo,
    [switch]$Build,
    [switch]$E2E
)

$ErrorActionPreference = 'Continue'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $RepoRoot
$phase1 = Join-Path $PSScriptRoot 'verify-phase1.ps1'
$args = @('-File', $phase1)
if ($NativeRepo) { $args += @('-NativeRepo', $NativeRepo) }
if ($Build) { $args += '-Build' }
if ($E2E) { $args += '-E2E' }
& powershell.exe -NoProfile -ExecutionPolicy Bypass @args
$code = $LASTEXITCODE
python -m pytest tests/unit/test_phase2_authz.py tests/unit/test_phase2_runtime.py tests/unit/test_platform_members.py -q --tb=line
if ($LASTEXITCODE -ne 0) { $code = $LASTEXITCODE }
python scripts/verify_phase2_site.py --preflight --report-dir deliverables/phase-02/v1.2/evidence
Write-Host "site preflight exit=$LASTEXITCODE (reported separately from the local gate)"
if ($code -ne 0) { exit $code }
exit 0
