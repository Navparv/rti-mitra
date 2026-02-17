#!/usr/bin/env pwsh
<#
.SYNOPSIS
    RTI Mitra — Master Deploy Script
.DESCRIPTION
    Detects which folders (backend / frontend) have changed since the last
    Git commit and deploys only the changed services to Fly.io.
    Use -Force to deploy both regardless of changes.
.EXAMPLE
    .\deploy.ps1                  # auto-detect changes & deploy
    .\deploy.ps1 -Backend         # deploy backend only
    .\deploy.ps1 -Frontend        # deploy frontend only
    .\deploy.ps1 -Force           # deploy both regardless of changes
    .\deploy.ps1 -DryRun          # show what would be deployed without deploying
#>

param(
    [switch]$Backend,       # Force deploy backend
    [switch]$Frontend,      # Force deploy frontend
    [switch]$Force,         # Deploy both regardless
    [switch]$DryRun         # Preview only, don't actually deploy
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

# ── Colors & helpers ──
function Write-Step  ($msg) { Write-Host "`n▶ $msg" -ForegroundColor Cyan }
function Write-Ok    ($msg) { Write-Host "  ✅ $msg" -ForegroundColor Green }
function Write-Skip  ($msg) { Write-Host "  ⏭️  $msg" -ForegroundColor DarkGray }
function Write-Warn  ($msg) { Write-Host "  ⚠️  $msg" -ForegroundColor Yellow }
function Write-Err   ($msg) { Write-Host "  ❌ $msg" -ForegroundColor Red }

# ── Pre-flight checks ──
Write-Host ""
Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Blue
Write-Host "║     RTI Mitra — Deploy to Fly.io     ║" -ForegroundColor Blue
Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Blue

# Check flyctl is installed
if (-not (Get-Command "flyctl" -ErrorAction SilentlyContinue) -and
    -not (Get-Command "fly" -ErrorAction SilentlyContinue)) {
    Write-Err "flyctl (Fly CLI) not found. Install from https://fly.io/docs/flyctl/install/"
    exit 1
}
$flyCli = if (Get-Command "fly" -ErrorAction SilentlyContinue) { "fly" } else { "flyctl" }

# Check git is available
if (-not (Get-Command "git" -ErrorAction SilentlyContinue)) {
    Write-Err "git not found. Please install Git."
    exit 1
}

# Must be run from repo root
$repoRoot = $PSScriptRoot
if (-not (Test-Path (Join-Path $repoRoot ".git"))) {
    Write-Err "No .git found in $repoRoot. Run this script from the repo root."
    exit 1
}

Push-Location $repoRoot

# ── Detect changes ──
Write-Step "Detecting changes..."

$deployBackend  = $false
$deployFrontend = $false

if ($Force) {
    Write-Warn "Force mode — deploying both services"
    $deployBackend  = $true
    $deployFrontend = $true
} elseif ($Backend -or $Frontend) {
    $deployBackend  = [bool]$Backend
    $deployFrontend = [bool]$Frontend
} else {
    # Auto-detect: check staged + unstaged + untracked changes vs last commit
    # Compare working tree against HEAD (or show everything if no commits yet)
    $hasCommits = git rev-parse HEAD 2>$null
    if ($LASTEXITCODE -ne 0) {
        # No commits yet — deploy everything
        Write-Warn "No commits found — deploying both services"
        $deployBackend  = $true
        $deployFrontend = $true
    } else {
        # Changed files: staged + unstaged + untracked
        $changedFiles = @()
        $changedFiles += git diff --name-only HEAD 2>$null
        $changedFiles += git diff --name-only --cached 2>$null
        $changedFiles += git ls-files --others --exclude-standard 2>$null

        # Also check last commit's changed files (for post-commit deploys)
        $changedFiles += git diff --name-only HEAD~1 HEAD 2>$null

        $changedFiles = $changedFiles | Sort-Object -Unique

        if ($changedFiles.Count -eq 0) {
            Write-Skip "No changes detected since last commit."
            Write-Host "`n  Use -Force to deploy anyway, or -Backend / -Frontend to target a service.`n" -ForegroundColor DarkGray
            Pop-Location
            exit 0
        }

        foreach ($f in $changedFiles) {
            if ($f -match "^backend/" -or $f -match "^backend\\") {
                $deployBackend = $true
            }
            if ($f -match "^frontend/" -or $f -match "^frontend\\") {
                $deployFrontend = $true
            }
        }

        # Root-level files (package.json, etc.) — deploy both to be safe
        $rootChanges = $changedFiles | Where-Object { $_ -notmatch "^(backend|frontend)[/\\]" }
        if ($rootChanges.Count -gt 0 -and -not $deployBackend -and -not $deployFrontend) {
            Write-Warn "Root-level files changed — deploying both services"
            $deployBackend  = $true
            $deployFrontend = $true
        }
    }
}

# Summary
$beStatus = if ($deployBackend)  { "DEPLOY" } else { "skip" }
$feStatus = if ($deployFrontend) { "DEPLOY" } else { "skip" }
Write-Host ""
Write-Host "  Backend  (rti-mitra-api) : $beStatus" -ForegroundColor $(if ($deployBackend) { "Green" } else { "DarkGray" })
Write-Host "  Frontend (rti-mitra)     : $feStatus" -ForegroundColor $(if ($deployFrontend) { "Green" } else { "DarkGray" })

if (-not $deployBackend -and -not $deployFrontend) {
    Write-Skip "Nothing to deploy."
    Pop-Location
    exit 0
}

if ($DryRun) {
    Write-Warn "Dry-run mode — skipping actual deployment."
    Pop-Location
    exit 0
}

# ── Deploy Backend ──
$failed = @()

if ($deployBackend) {
    Write-Step "Deploying Backend → rti-mitra-api (Fly.io)..."
    Push-Location (Join-Path $repoRoot "backend")
    try {
        & $flyCli deploy --ha=false
        if ($LASTEXITCODE -eq 0) {
            Write-Ok "Backend deployed successfully!"
        } else {
            Write-Err "Backend deployment failed (exit code $LASTEXITCODE)"
            $failed += "backend"
        }
    } catch {
        Write-Err "Backend deployment error: $_"
        $failed += "backend"
    }
    Pop-Location
}

# ── Deploy Frontend ──
if ($deployFrontend) {
    Write-Step "Deploying Frontend → rti-mitra (Fly.io)..."
    Push-Location (Join-Path $repoRoot "frontend")
    try {
        & $flyCli deploy --ha=false
        if ($LASTEXITCODE -eq 0) {
            Write-Ok "Frontend deployed successfully!"
        } else {
            Write-Err "Frontend deployment failed (exit code $LASTEXITCODE)"
            $failed += "frontend"
        }
    } catch {
        Write-Err "Frontend deployment error: $_"
        $failed += "frontend"
    }
    Pop-Location
}

# ── Summary ──
Write-Host ""
Write-Host "══════════════════════════════════════" -ForegroundColor Blue
if ($failed.Count -eq 0) {
    Write-Host "  All deployments succeeded! 🚀" -ForegroundColor Green
    if ($deployBackend)  { Write-Host "    API : https://rti-mitra-api.fly.dev" -ForegroundColor Cyan }
    if ($deployFrontend) { Write-Host "    Web : https://rti-mitra.fly.dev" -ForegroundColor Cyan }
} else {
    Write-Host "  Some deployments failed: $($failed -join ', ')" -ForegroundColor Red
    Pop-Location
    exit 1
}
Write-Host "══════════════════════════════════════" -ForegroundColor Blue
Write-Host ""

Pop-Location
