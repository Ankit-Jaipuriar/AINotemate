# Start Backend
Write-Host "Starting Backend..."
$backendProcess = Start-Process -FilePath "powershell.exe" -ArgumentList "-NoExit", "-Command", "& { cd '$PSScriptRoot\backend'; ..\venv\Scripts\python.exe -m uvicorn main:app --reload --port 8000 }" -PassThru -WindowStyle Normal

# Start Frontend
Write-Host "Starting Frontend..."
Set-Location "$PSScriptRoot\frontend"
npm run dev

# Cleanup on exit
Stop-Process -Id $backendProcess.Id -ErrorAction SilentlyContinue
