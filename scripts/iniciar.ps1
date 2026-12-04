# Levanta GymCoach AI para la demo: Docker (n8n), Ollama y la app. Cerrar la ventana apaga la app.
$raiz = Split-Path $PSScriptRoot -Parent
Set-Location $raiz

function Test-Url($url) {
    try { Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3 | Out-Null; $true } catch { $false }
}

Write-Host "1/3 Docker y n8n..."
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Start-Process "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe"
    for ($i = 0; $i -lt 45; $i++) { Start-Sleep 4; docker info *> $null; if ($LASTEXITCODE -eq 0) { break } }
}
docker compose up -d *> $null
if ($LASTEXITCODE -ne 0) { Write-Warning "n8n no arrancó; la app funciona igual (sin recordatorios)." }

Write-Host "2/3 Ollama..."
if (-not (Test-Url "http://127.0.0.1:11434/api/tags")) {
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
}

Write-Host "3/3 App en http://127.0.0.1:8000/app"
if (Test-Url "http://127.0.0.1:8000/app") {
    Start-Process "http://127.0.0.1:8000/app"
    Write-Host "La app ya estaba encendida."
    return
}
Start-Job { Start-Sleep 6; Start-Process "http://127.0.0.1:8000/app" } | Out-Null
& "$raiz\.venv\Scripts\uvicorn.exe" api.main:create_app --factory --host 127.0.0.1 --port 8000
