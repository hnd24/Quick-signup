"""Web thu thập thông tin đăng ký tài khoản aibot qua mã QR.

Không gọi API: chỉ lưu thông tin, tự sinh tên đăng nhập, xuất Excel đúng mẫu "Nhập Excel" của màn Quản lý người dùng.
"""

import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import unicodedata
from collections import defaultdict, deque
from datetime import datetime
from io import BytesIO
from pathlib import Path
from zoneinfo import ZoneInfo

import qrcode
import qrcode.image.svg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Font
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _env_int(name: str, default: int) -> int:
    try:
        return int(_env(name, str(default)))
    except ValueError:
        sys.exit(f"[cấu hình] {name} phải là số nguyên")


DEFAULT_PASSWORD = _env("DEFAULT_PASSWORD")
DEFAULT_ROLE = _env("DEFAULT_ROLE", "user")
DEFAULT_GROUPS = _env("DEFAULT_GROUPS")
USERNAME_STYLE = _env("USERNAME_STYLE", "short")
# Hậu tố tên đăng nhập: unit = viết tắt đơn vị (annv.vptu) · number = 2 chữ số (annv.47)
# · unit_number = cả hai (annv.vptu.47) · none = không thêm
USERNAME_SUFFIX_MODE = _env("USERNAME_SUFFIX_MODE", "unit")
USERNAME_SUFFIX = _env("USERNAME_SUFFIX").lower()
EMAIL_FALLBACK_DOMAIN = _env("EMAIL_FALLBACK_DOMAIN").lstrip("@").lower()
EVENT_TITLE = _env("EVENT_TITLE", "Đăng ký tài khoản aibot")
INVITE_CODE = _env("INVITE_CODE") or secrets.token_urlsafe(8)
MAX_ACCOUNTS = _env_int("MAX_ACCOUNTS", 300)
EXPIRES_HOURS = _env_int("EXPIRES_HOURS", 8)
PORT = _env_int("PORT", 8080)
PUBLIC_URL = _env("PUBLIC_URL").rstrip("/")

IN_DOCKER = Path("/.dockerenv").exists()
# Docker Desktop (Windows) gom mọi điện thoại về một IP → mặc định tắt giới hạn theo IP khi chạy Docker
MAX_SUBMITS_PER_IP = _env_int("MAX_SUBMITS_PER_IP", 0 if IN_DOCKER else 10)
ADMIN_KEY = _env("ADMIN_KEY") or secrets.token_urlsafe(12)
TZ = ZoneInfo("Asia/Ho_Chi_Minh")

# Mọi tệp kết quả nằm trong data/ (Docker gắn thư mục này ra máy thật)
DATA_DIR = Path(_env("DATA_DIR") or BASE_DIR / "data")
DATA_FILE = DATA_DIR / "dang_ky.json"
# Những người đã được tạo tài khoản: chuyển khỏi dang_ky.json sang đây (move_created.py)
CREATED_FILE = DATA_DIR / "da_tao_tai_khoan.json"
UNITS_FILE = BASE_DIR / "units.txt"
# Danh sách tên đã có trên hệ thống: đặt cạnh app.py hoặc trong data/
EXISTING_FILE = next((p for p in (BASE_DIR / "existing_usernames.txt", DATA_DIR / "existing_usernames.txt")
                      if p.exists()), DATA_DIR / "existing_usernames.txt")

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+ .-]{8,15}$")
STARTED_AT = time.time()
IP_WINDOW_SECONDS = 600

if not DEFAULT_PASSWORD:
    sys.exit("[cấu hình] Thiếu DEFAULT_PASSWORD trong .env")
if DEFAULT_ROLE not in ("user", "admin"):
    sys.exit("[cấu hình] DEFAULT_ROLE chỉ nhận 'user' hoặc 'admin'")
if USERNAME_SUFFIX_MODE not in ("unit", "number", "unit_number", "none"):
    sys.exit("[cấu hình] USERNAME_SUFFIX_MODE chỉ nhận 'unit', 'number', 'unit_number' hoặc 'none'")
if USERNAME_STYLE not in ("short", "full"):
    sys.exit("[cấu hình] USERNAME_STYLE chỉ nhận 'short' hoặc 'full'")
if not UNITS_FILE.is_file():
    sys.exit("[cấu hình] Thiếu units.txt — chép từ units.example.txt rồi ghi danh sách đơn vị")


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    return [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines()
            if ln.strip() and not ln.lstrip().startswith("#")]


# Mỗi dòng units.txt là đường dẫn tổ chức trên hệ thống ("Cha / Con"); ô chọn hiện cấp cuối
# Dòng có thể kèm viết tắt tự đặt sau dấu "|": "Cơ quan A / Văn phòng | vp"
UNITS: list[str] = []
UNIT_ABBR: dict[str, str] = {}
for _line in _read_lines(UNITS_FILE):
    _path, _, _abbr = _line.partition("|")
    _path = " / ".join(p.strip() for p in _path.split("/"))
    UNITS.append(_path)
    if _abbr.strip():
        UNIT_ABBR[_path] = re.sub(r"[^a-z0-9]", "", _abbr.strip().lower())
UNIT_LABELS = {u: u.split("/")[-1].strip() for u in UNITS}
OTHER_UNIT = "__other__"
EXISTING_USERNAMES = {u.lower() for u in _read_lines(EXISTING_FILE)}


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


# Trong Docker không tự biết IP LAN của máy thật → để chỗ trống cho người dùng điền
_BASE_URL = PUBLIC_URL or (f"http://<IP-LAN-may-ban>:{PORT}" if IN_DOCKER else f"http://{_lan_ip()}:{PORT}")
SIGNUP_LINK = f"{_BASE_URL}/?code={INVITE_CODE}"

_lock = threading.Lock()
_ip_hits: dict[str, deque] = defaultdict(deque)


def _load_created() -> list[dict]:
    if not CREATED_FILE.exists():
        return []
    return json.loads(CREATED_FILE.read_text(encoding="utf-8") or "[]")


def _load_records() -> list[dict]:
    if not DATA_FILE.exists():
        return []
    return json.loads(DATA_FILE.read_text(encoding="utf-8") or "[]")


def _save_records(records: list[dict]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = DATA_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DATA_FILE)


def _ascii(text: str) -> str:
    # Bỏ dấu tiếng Việt, chỉ giữ a-z0-9 và khoảng trắng
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9 ]+", " ", text)


def _base_username(name: str) -> str:
    words = _ascii(name).split()
    if not words:
        return "user"
    if USERNAME_STYLE == "full":
        base = "".join(words)
    else:
        # Nguyễn Văn An → annv
        base = words[-1] + "".join(w[0] for w in words[:-1])
    return base[:50]


def _unit_abbr(unit: str) -> str:
    # Viết tắt đơn vị: lấy chữ đầu mỗi từ của cấp cuối (Văn phòng Cơ quan → vpcq), tối đa 8 ký tự
    if unit in UNIT_ABBR:
        return UNIT_ABBR[unit]
    words = _ascii(unit.split("/")[-1]).split()
    return "".join(w[0] for w in words)[:8]


def _make_username(name: str, unit: str, taken: set[str]) -> str:
    base = _base_username(name)
    fixed = f".{USERNAME_SUFFIX}" if USERNAME_SUFFIX else ""
    if USERNAME_SUFFIX_MODE in ("number", "unit_number"):
        abbr = _unit_abbr(unit) if USERNAME_SUFFIX_MODE == "unit_number" else ""
        head = f"{base}.{abbr}" if abbr else base
        # 2 chữ số ngẫu nhiên, còn trống thì lấy; hết 2 số mới sang 3 số
        for digits in (2, 3):
            pool = [str(n) for n in range(10 ** (digits - 1), 10 ** digits)]
            secrets.SystemRandom().shuffle(pool)
            for num in pool:
                candidate = f"{head}.{num}{fixed}"
                if candidate not in taken:
                    return candidate
    abbr = _unit_abbr(unit) if USERNAME_SUFFIX_MODE == "unit" else ""
    suffix = (f".{abbr}" if abbr else "") + fixed
    candidate = base + suffix
    n = 1
    while len(candidate) < 3 or candidate in taken:
        n += 1
        candidate = f"{base}{n}{suffix}"
    return candidate


def _closed_reason(count: int) -> str | None:
    if EXPIRES_HOURS > 0 and time.time() - STARTED_AT > EXPIRES_HOURS * 3600:
        return "Đợt đăng ký đã kết thúc."
    if MAX_ACCOUNTS > 0 and count >= MAX_ACCOUNTS:
        return "Đợt đăng ký đã đủ số lượng."
    return None


def _check_code(code: str | None) -> bool:
    return bool(code) and secrets.compare_digest(code, INVITE_CODE)


def _rate_limited(ip: str) -> bool:
    if MAX_SUBMITS_PER_IP <= 0:
        return False
    now = time.time()
    hits = _ip_hits[ip]
    while hits and now - hits[0] > IP_WINDOW_SECONDS:
        hits.popleft()
    if len(hits) >= MAX_SUBMITS_PER_IP:
        return True
    hits.append(now)
    return False


def _require_admin(request: Request, key: str | None) -> None:
    # Trang quản trị: cần khoá quản trị (hoặc mở thẳng trên máy chạy server khi không dùng Docker)
    is_local = bool(request.client) and request.client.host in ("127.0.0.1", "::1") and not IN_DOCKER
    if not (is_local or (key and secrets.compare_digest(key, ADMIN_KEY))):
        raise HTTPException(404)


class RegisterIn(BaseModel):
    code: str = Field(max_length=100)
    name: str = Field(min_length=1, max_length=100)
    unit: str = Field(min_length=1, max_length=300)
    unit_other: str = Field(default="", max_length=200)
    position: str = Field(default="", max_length=150)
    phone: str = Field(default="", max_length=20)
    email: str = Field(default="", max_length=200)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.get("/")
def index():
    return FileResponse(BASE_DIR / "static" / "index.html")


@app.get("/api/status")
def status(code: str | None = None):
    if not _check_code(code):
        return {"open": False, "message": "Đường dẫn không hợp lệ. Vui lòng quét lại mã QR."}
    reason = _closed_reason(len(_load_records()))
    return {
        "open": reason is None,
        "message": reason or "",
        "title": EVENT_TITLE,
        "password": DEFAULT_PASSWORD,
        "email_required": not EMAIL_FALLBACK_DOMAIN,
        "units": [{"value": u, "label": UNIT_LABELS[u]} for u in UNITS],
    }


@app.post("/api/register")
def register(data: RegisterIn, request: Request):
    ip = request.client.host if request.client else "?"
    if not _check_code(data.code):
        raise HTTPException(403, "Đường dẫn không hợp lệ. Vui lòng quét lại mã QR.")
    if _rate_limited(ip):
        raise HTTPException(429, "Bạn gửi quá nhiều lần, vui lòng thử lại sau ít phút.")

    # Chuẩn hoá họ tên: gộp khoảng trắng, viết hoa chữ đầu mỗi từ
    name = " ".join(w[:1].upper() + w[1:].lower() for w in data.name.split())
    email = data.email.strip().lower()
    phone = data.phone.strip()
    if not _ascii(name).strip():
        return JSONResponse({"detail": "Vui lòng nhập họ và tên.", "field": "name"}, 422)
    # Chọn "Đơn vị khác" thì lấy tên tự nhập
    unit_custom = data.unit == OTHER_UNIT
    unit = " ".join(data.unit_other.split()) if unit_custom else data.unit
    # Gõ tay trùng tên một đơn vị trong danh sách (không phân biệt dấu) → dùng đơn vị đó
    if unit_custom and unit:
        hit = next((u for u in UNITS if _ascii(UNIT_LABELS[u]).split() == _ascii(unit).split()), None)
        if hit:
            unit, unit_custom = hit, False
    if unit_custom and not unit:
        return JSONResponse({"detail": "Vui lòng nhập tên đơn vị.", "field": "unit_other"}, 422)
    if not unit_custom and unit not in UNIT_LABELS:
        return JSONResponse({"detail": "Vui lòng chọn đơn vị.", "field": "unit"}, 422)
    if email and not EMAIL_RE.match(email):
        return JSONResponse({"detail": "Email không hợp lệ.", "field": "email"}, 422)
    if not email and not EMAIL_FALLBACK_DOMAIN:
        return JSONResponse({"detail": "Vui lòng nhập email.", "field": "email"}, 422)
    if phone and not PHONE_RE.match(phone):
        return JSONResponse({"detail": "Số điện thoại không hợp lệ.", "field": "phone"}, 422)

    with _lock:
        records = _load_records()
        if reason := _closed_reason(len(records)):
            raise HTTPException(403, reason)
        # Cùng họ tên + đơn vị đã đăng ký → trả lại tài khoản cũ, không tạo dòng trùng
        created = _load_created()
        for r in records + created:
            if r["name"].lower() == name.lower() and r["unit"].lower() == unit.lower():
                return {"username": r["username"], "password": DEFAULT_PASSWORD, "duplicate": True}
        taken = EXISTING_USERNAMES | {r["username"] for r in records + created}
        username = _make_username(name, unit, taken)
        records.append({
            "time": datetime.now(TZ).isoformat(timespec="seconds"),
            "ip": ip,
            "name": name,
            "username": username,
            "email": email or f"{username}@{EMAIL_FALLBACK_DOMAIN}",
            "email_generated": not email,
            "phone": phone,
            "position": data.position.strip(),
            "unit": unit,
            "unit_custom": unit_custom,
        })
        _save_records(records)
    return {"username": username, "password": DEFAULT_PASSWORD, "duplicate": False}


@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request, key: str | None = None):
    _require_admin(request, key)
    q = f"?key={key}" if key else ""
    records = _load_records()
    link = SIGNUP_LINK
    # Chưa biết IP: dựng link theo địa chỉ đang dùng để mở trang quản trị (mở bằng IP LAN thì ra link đúng)
    host = request.headers.get("host", "")
    if not PUBLIC_URL and IN_DOCKER and host and not host.startswith(("localhost", "127.0.0.1")):
        link = f"http://{host}/?code={INVITE_CODE}"
    svg = qrcode.make(link, image_factory=qrcode.image.svg.SvgPathImage, box_size=12).to_string(encoding="unicode")
    esc = lambda s: (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))  # noqa: E731
    rows = "".join(
        f"<tr><td>{i}</td><td>{esc(r['name'])}</td><td><b>{esc(r['username'])}</b></td>"
        f"<td>{esc(UNIT_LABELS.get(r['unit'], r['unit']))}{' <i style=color:#b45309>(tự nhập)</i>' if r.get('unit_custom') else ''}</td><td>{esc(r['position'])}</td>"
        f"<td>{esc(r['phone'])}</td><td>{esc(r['email'])}</td><td>{esc(r['time'][11:16])}</td>"
        f"<td><form method=post action='/admin/delete/{esc(r['username'])}{esc(q)}' "
        f"onsubmit=\"this.querySelector('button').disabled=true\"><button>Xoá</button></form></td></tr>"
        for i, r in enumerate(reversed(records), 1)
    )
    reason = _closed_reason(len(records)) or "Đang mở"
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><title>Quản trị đăng ký</title>
<meta http-equiv="refresh" content="20">
<style>body{{font-family:system-ui,sans-serif;margin:0;padding:20px;color:#111;display:flex;gap:28px;flex-wrap:wrap}}
.qr{{text-align:center;flex:0 0 420px}}.qr svg{{width:400px;height:auto}}code{{word-break:break-all;font-size:13px}}
.list{{flex:1;min-width:600px}}table{{border-collapse:collapse;width:100%;font-size:14px}}
td,th{{border-bottom:1px solid #e5e7eb;padding:6px 8px;text-align:left}}th{{background:#f9fafb}}
a.btn{{display:inline-block;background:#1d4ed8;color:#fff;padding:9px 14px;border-radius:8px;text-decoration:none;font-weight:600}}
button{{font-size:12px}}</style></head><body>
<div class="qr"><h2>{esc(EVENT_TITLE)}</h2>{svg}<p><code>{esc(link)}</code></p></div>
<div class="list"><h2>Đã đăng ký: {len(records)}{f" / {MAX_ACCOUNTS}" if MAX_ACCOUNTS else ""} · {reason}</h2>
<p><a class="btn" href="/admin/export.xlsx{esc(q)}">Tải Excel để nhập hàng loạt</a>
<span style="color:#6b7280;font-size:13px">· Dữ liệu lưu tại: data/{DATA_FILE.name}</span></p>
<table><tr><th>#</th><th>Họ và tên</th><th>Tên đăng nhập</th><th>Đơn vị</th><th>Chức vụ</th><th>SĐT</th><th>Email</th><th>Giờ</th><th></th></tr>{rows}</table></div>
</body></html>"""


@app.post("/admin/delete/{username}")
def admin_delete(username: str, request: Request, key: str | None = None):
    _require_admin(request, key)
    with _lock:
        records = [r for r in _load_records() if r["username"] != username]
        _save_records(records)
    back = "/admin" + (f"?key={key}" if key else "")
    return HTMLResponse(f'<meta http-equiv="refresh" content="0;url={back}">')


def _build_xlsx(records: list[dict]) -> bytes:
    wb = Workbook()
    # Sheet đầu tiên phải là dữ liệu — chức năng nhập Excel chỉ đọc sheet đầu
    ws = wb.active
    ws.title = "Thông tin người dùng"
    headers = ["Họ và tên", "Tên đăng nhập", "Email", "Mật khẩu", "Quyền hạn", "Quyền AI Local", "Quyền AI Pro",
               "Local URL", "API Key", "Hỗ trợ Kỹ thuật", "Kỹ năng", "Nhóm", "Tổ chức",
               "Chức vụ (tham khảo)", "Số điện thoại (tham khảo)", "Email tự sinh (tham khảo)",
               "Đơn vị tự nhập (tham khảo)"]
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in records:
        ws.append([r["name"], r["username"], r["email"], DEFAULT_PASSWORD, DEFAULT_ROLE, "Không", "Có",
                   "", "", "Không", "", DEFAULT_GROUPS, r["unit"],
                   r["position"], r["phone"], "Có" if r["email_generated"] else "",
                   "Có" if r.get("unit_custom") else ""])
    widths = [26, 18, 30, 12, 10, 8, 8, 6, 6, 8, 6, 20, 50, 24, 16, 10, 10]
    for col, w in zip("ABCDEFGHIJKLMNOPQ", widths):
        ws.column_dimensions[col].width = w
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


@app.get("/admin/export.xlsx")
def admin_export(request: Request, key: str | None = None):
    _require_admin(request, key)
    buf = BytesIO(_build_xlsx(_load_records()))
    name = f"dang_ky_aibot_{datetime.now(TZ):%Y%m%d_%H%M}.xlsx"
    return StreamingResponse(buf, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


if __name__ == "__main__":
    import uvicorn

    print(f"\nLink đăng ký : {SIGNUP_LINK}")
    if IN_DOCKER and not PUBLIC_URL:
        print("  → Thay <IP-LAN-may-ban> bằng IP của máy (Linux: hostname -I · Windows: ipconfig),")
        print("    hoặc chạy ./start.sh / start.bat để tự điền, hoặc đặt PUBLIC_URL trong .env")
    print(f"Trang quản trị: http://localhost:{PORT}/admin?key={ADMIN_KEY}")
    print(f"Dữ liệu lưu tại: {DATA_FILE}  (Docker: thư mục data/ cạnh docker-compose.yml)")
    print(f"Đơn vị: {len(UNITS)} · Mật khẩu mặc định: {DEFAULT_PASSWORD} · Tên đăng nhập: {USERNAME_STYLE}"
          f" + hậu tố {USERNAME_SUFFIX_MODE} · Tên đã có trên hệ thống: {len(EXISTING_USERNAMES)}")
    for u in UNITS:
        print(f"  .{_unit_abbr(u) or '-':<9} {UNIT_LABELS[u]}")
    print()
    sys.stdout.flush()
    uvicorn.run(app, host="0.0.0.0", port=8080 if IN_DOCKER else PORT, log_level="warning")
