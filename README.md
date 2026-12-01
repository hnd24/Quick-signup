# quick-signup — Thu thập đăng ký tài khoản aibot

Người dùng mở link (quét QR) → điền họ tên, đơn vị, (chức vụ, SĐT, email) → tool tự sinh **tên đăng nhập**, hiện cùng
**mật khẩu mặc định** (không sửa được) để người dùng chụp lại. Tool **không gọi API, không tạo tài khoản** — chỉ lưu
thông tin vào **`data/dang_ky.json`** (nằm trên máy thật, xoá container không mất).

## Chạy

```bash
docker compose up --build        # thêm -d để chạy ngầm, xem lại link: docker compose logs
```

Log in ra:

```
Link đăng ký : http://<IP>:8080/?code=<INVITE_CODE>     ← đưa link này vào tool tạo QR
Trang quản trị: http://localhost:8080/admin?key=<ADMIN_KEY>
```

Tắt: `Ctrl+C` (hoặc `docker compose down` nếu chạy `-d`).

## Lần đầu trên một máy mới (vd máy Windows)

1. Chép cả thư mục `quick-signup/` (bỏ `.venv/` nếu có). Cài Docker Desktop.
2. Có sẵn `.env` và `units.txt`; nếu chưa: `copy .env.example .env`, `copy units.example.txt units.txt`.
3. Xem IP của máy: Windows `ipconfig` (dòng IPv4 của card WiFi) · Linux `hostname -I`.
4. Sửa trong `.env`: `PUBLIC_URL=http://<IP>:8080`.
5. `docker compose up --build`.
6. Windows: khi được hỏi tường lửa chọn **Allow**; mạng WiFi đặt **Private**. Điện thoại vẫn không vào được thì
   mở cổng (PowerShell quyền Admin):
   `New-NetFirewallRule -DisplayName "quick-signup 8080" -Direction Inbound -Protocol TCP -LocalPort 8080 -Action Allow`
   · Linux: `sudo ufw allow 8080/tcp`.

## Khi nào phải tạo lại QR

Link = `PUBLIC_URL` + `INVITE_CODE`. `INVITE_CODE` đã cố định trong `.env` nên chỉ cần tạo lại QR khi **IP đổi**
(đổi WiFi, đổi máy): sửa `PUBLIC_URL` → `docker compose up --build` → lấy link mới tạo QR.

Không muốn sửa tay: để trống `PUBLIC_URL` rồi chạy `./start.sh` (Linux) hoặc `start.bat` (Windows) — script tự lấy IP.

## Kiểm tra trước buổi

- Điện thoại vào **cùng WiFi** với máy → mở link → đăng ký thử → thấy dòng mới ở trang quản trị.
- Xoá dòng thử bằng nút **Xoá** ở trang quản trị.
- WiFi nơi tổ chức chặn các máy thấy nhau (mở link không được) → phát WiFi từ chính máy chạy tool (tool không cần Internet).

## Cấu hình (`.env`)

| Biến | Ý nghĩa |
| --- | --- |
| `PUBLIC_URL` | Địa chỉ in trong link, `http://<IP LAN>:8080` |
| `INVITE_CODE` / `ADMIN_KEY` | Mã trong link đăng ký / khoá trang quản trị — để trống thì mỗi lần chạy sinh mới |
| `DEFAULT_PASSWORD` | Mật khẩu hiện cho người dùng (bắt buộc) |
| `USERNAME_STYLE` | `short`: Nguyễn Văn An → `annv` · `full` → `nguyenvanan`; trùng thì thêm số `annv2` |
| `USERNAME_SUFFIX_MODE` | `unit_number` (đang dùng): `annv.vptu.47` · `unit`: `annv.vptu` · `number`: `annv.47` · `none` |
| `USERNAME_SUFFIX` | Hậu tố cố định thêm cuối cùng, vd `dt` → `annv.vptu.dt` |
| `EMAIL_FALLBACK_DOMAIN` | Bỏ trống email → ghi `<tên đăng nhập>@<miền này>` |
| `MAX_ACCOUNTS` / `EXPIRES_HOURS` | Trần số người / tự đóng sau N giờ |

`units.txt`: mỗi dòng một đơn vị, ghi **đường dẫn đầy đủ đúng như trên aibot** (`Cơ quan A / Phòng Tổ chức`).
Các tổ chức này phải tồn tại trên aibot trước khi nhập tài khoản.

## Sau buổi

Gửi `data/dang_ky.json` để dựng file Excel nhập hàng loạt. Xong thì xoá `data/` (chứa thông tin cá nhân).
