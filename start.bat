@echo off
rem Chạy tool bằng Docker rồi in link đăng ký, link quản trị và mã QR
chcp 65001 >nul
cd /d "%~dp0"
if not exist .env ( echo Chua co .env - chay: copy .env.example .env & pause & exit /b 1 )
if not exist units.txt ( echo Chua co units.txt - chay: copy units.example.txt units.txt & pause & exit /b 1 )
rem PUBLIC_URL trong .env de trong thi tu lay IP LAN cua may
set "PUB=" & set "PORT=8080"
for /f "tokens=1,* delims==" %%a in ('findstr /b "PUBLIC_URL= PORT=" .env') do (
  if "%%a"=="PUBLIC_URL" set "PUB=%%b"
  if "%%a"=="PORT" if not "%%b"=="" set "PORT=%%b"
)
if "%PUB%"=="" (
  for /f "usebackq delims=" %%i in (`powershell -NoProfile -Command "(Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1).IPv4Address.IPAddress"`) do set "PUBLIC_URL=http://%%i:%PORT%"
)
docker compose up -d --build --force-recreate || ( pause & exit /b 1 )
for /l %%i in (1,1,30) do (
  docker compose logs --no-log-prefix 2>nul | findstr /c:"Link" >nul && goto show
  timeout /t 1 /nobreak >nul
)
echo Tool chua khoi dong duoc, log:
docker compose logs --no-log-prefix --tail 30
pause & exit /b 1
:show
echo.
docker compose logs --no-log-prefix | findstr /c:"Link" /c:"admin?key" /c:"dang_ky.json"
pause
