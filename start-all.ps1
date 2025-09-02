# PowerShell script to start all trading engine services
Write-Host "Starting Trading Engine Services..." -ForegroundColor Green

# Start Market Data Service
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn services.market_data.app:app --reload --port 8000"

# Start Pricing Service  
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn services.pricing_mc.app:app --reload --port 8001"

# Start OMS Service
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn services.oms.app:app --reload --port 8002"

# Start Backtester Service
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn services.backtester.app:app --reload --port 8003"

# Start UI Service
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; uvicorn services.ui.app:app --reload --port 8004"

Write-Host "All services starting in separate windows..." -ForegroundColor Yellow
Write-Host "Market Data: http://127.0.0.1:8000" -ForegroundColor Cyan
Write-Host "Pricing: http://127.0.0.1:8001" -ForegroundColor Cyan  
Write-Host "OMS: http://127.0.0.1:8002" -ForegroundColor Cyan
Write-Host "Backtester: http://127.0.0.1:8003" -ForegroundColor Cyan
Write-Host "UI Dashboard: http://127.0.0.1:8004" -ForegroundColor Green