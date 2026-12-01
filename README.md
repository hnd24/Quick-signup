# quick-signup — Đăng ký nhanh tài khoản aibot qua mã QR

Người dùng quét QR → mở form trên điện thoại → nhập họ tên, tên đăng nhập, email, mật khẩu → server này gọi
`POST /users/signup` của chatbot-tgg-api bằng **tài khoản dịch vụ**. Token chỉ nằm ở server, trình duyệt không thấy.

## Chạy

```bash
cp .env.example .env   # điền thông tin (xem chú thích trong tệp)
./run.sh               # lần đầu tự tạo .venv và cài thư viện
```

- Terminal in mã QR + link. Trang QR to để chiếu: http://127.0.0.1:8080/admin (chỉ mở được trên chính máy này).
- Tắt: `Ctrl+C`. Mỗi lần chạy lại, mã mời tự sinh mới (trừ khi đặt `INVITE_CODE`), nên QR cũ hết hiệu lực.

## Bảo vệ đã có

- Vai trò / tổ chức / bot / nhóm do `.env` quyết định; form không gửi được các trường này. Chặn cấu hình `super-admin`.
- Mã mời trong link QR; trần số tài khoản (`MAX_ACCOUNTS`); tự đóng sau `EXPIRES_HOURS`; giới hạn lượt gửi mỗi IP.
- Tên đăng nhập, mật khẩu (chính sách), trùng tên… do chính tgg-api kiểm; lỗi hiện câu tiếng Việt.
- Nhật ký `signups.log` (thời điểm, IP, tên đăng nhập, kết quả) — không ghi mật khẩu.

## Lưu ý mạng

- Cùng WiFi/LAN: dùng mặc định (QR trỏ IP LAN). Mở cổng trên tường lửa nếu cần: `sudo ufw allow 8080/tcp`.
- Truy cập từ ngoài qua tunnel (cloudflared/ngrok): đặt `PUBLIC_URL` = địa chỉ tunnel. Khi đó trang công khai trên
  Internet; giới hạn theo IP kém tác dụng vì mọi lượt đi qua IP của tunnel.
- HTTP thường trong LAN: mật khẩu đi qua WiFi không mã hoá — chấp nhận cho đợt ngắn, xong thì tắt.

## Sau đợt đăng ký

Tắt server; đổi mật khẩu hoặc khoá tài khoản dịch vụ nếu chỉ dùng cho đợt này.
# Quick-signup
