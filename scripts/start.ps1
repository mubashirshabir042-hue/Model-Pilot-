# Starts the ModelPilot API (port 8000) and dashboard (port 5173) in two new windows.
$root = Split-Path -Parent $PSScriptRoot
Start-Process powershell -ArgumentList '-NoExit', '-Command', "cd '$root\backend'; ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -ArgumentList '-NoExit', '-Command', "cd '$root\frontend'; npm run dev"
Write-Host "API:       http://127.0.0.1:8000/docs"
Write-Host "Dashboard: http://localhost:5173"
