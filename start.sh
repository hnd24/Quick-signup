#!/usr/bin/env bash
# Chạy tool bằng Docker rồi in link đăng ký, link quản trị và mã QR
set -e
cd "$(dirname "$0")"
[ -f .env ] || { echo "Chưa có .env — chạy: cp .env.example .env"; exit 1; }
[ -f units.txt ] || { echo "Chưa có units.txt — chạy: cp units.example.txt units.txt"; exit 1; }
# PUBLIC_URL trống trong .env → tự lấy IP LAN của máy
PUB=$(grep -E '^PUBLIC_URL=' .env | cut -d= -f2- | tr -d '[:space:]')
PORT=$(grep -E '^PORT=' .env | cut -d= -f2- | tr -d '[:space:]'); PORT=${PORT:-8080}
if [ -z "$PUB" ]; then
  IP=$(ip route get 1.1.1.1 2>/dev/null | awk '{for(i=1;i<=NF;i++) if($i=="src") print $(i+1)}')
  [ -n "$IP" ] || IP=$(hostname -I | awk '{print $1}')
  export PUBLIC_URL="http://$IP:$PORT"
fi
docker compose up -d --build --force-recreate
# Chờ tool in link (tối đa 30 giây)
for _ in $(seq 1 30); do
  if docker compose logs --no-log-prefix 2>/dev/null | grep -q "Link đăng ký"; then
    echo; docker compose logs --no-log-prefix | grep -E "Link đăng ký|Trang quản trị|Dữ liệu lưu" | tail -3; exit 0
  fi
  sleep 1
done
echo "Tool chưa khởi động được, log:"; docker compose logs --no-log-prefix --tail 30; exit 1
