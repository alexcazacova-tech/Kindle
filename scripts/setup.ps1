# Jarvis OS local setup (Windows PowerShell). Safe to re-run.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)
python -m venv .venv
& .\.venv\Scripts\Activate.ps1
python -m pip install -U pip
pip install -e ".[voice,dev]"
if (-not (Test-Path config\profile.yaml)) { Copy-Item config\profile.example.yaml config\profile.yaml }
if (Get-Command ollama -ErrorAction SilentlyContinue) { ollama pull qwen3:8b }
else { Write-Host "!! Ollama not found. Install: winget install Ollama.Ollama   then: ollama pull qwen3:8b" }
jarvis setup-voice
jarvis doctor
Write-Host "`nNext: edit config\profile.yaml and SOUL.md, then:  .\.venv\Scripts\Activate.ps1 ; jarvis serve"
