#!/usr/bin/env pwsh
# Project cleanup script
# Removes duplicate virtual environments and generated cache directories.

param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

Write-Host "Project structure cleanup" -ForegroundColor Cyan
Write-Host "Project root: $(Get-Location)" -ForegroundColor Green

if (-not (Test-Path "run.py") -or -not (Test-Path "requirements.txt")) {
    Write-Host "ERROR: run.py or requirements.txt not found in the current directory." -ForegroundColor Red
    exit 1
}

$itemsToRemove = @(
    ".venv",
    "app/__pycache__",
    "src/__pycache__",
    "tests/__pycache__",
    ".pytest_cache"
)

Write-Host "Cleanup plan:" -ForegroundColor Yellow
foreach ($item in $itemsToRemove) {
    if (Test-Path $item) {
        Write-Host "  remove: $item"
    } else {
        Write-Host "  skip:   $item"
    }
}

if (-not $Force) {
    $response = Read-Host "Continue? (yes/no)"
    if ($response -ne "yes") {
        Write-Host "Cleanup cancelled." -ForegroundColor Yellow
        exit 0
    }
} else {
    Write-Host "Force mode enabled; skipping confirmation." -ForegroundColor Green
}

$removedCount = 0
foreach ($item in $itemsToRemove) {
    if (Test-Path $item) {
        Write-Host "Removing $item ..." -NoNewline
        Remove-Item -Recurse -Force $item
        Write-Host " done" -ForegroundColor Green
        $removedCount++
    }
}

Write-Host "Removed $removedCount item(s)." -ForegroundColor Green

Write-Host "Verifying critical files remain..." -ForegroundColor Yellow
$criticalFiles = @("run.py", "requirements.txt", ".env", "app/app.py", "models/model.pkl")
foreach ($file in $criticalFiles) {
    if (-not (Test-Path $file)) {
        Write-Host "Missing critical file: $file" -ForegroundColor Red
        exit 1
    }
}

Write-Host "Cleanup finished successfully." -ForegroundColor Green
