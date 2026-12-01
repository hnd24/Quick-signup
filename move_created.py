"""Chuyển những người đã tạo tài khoản từ data/dang_ky.json sang data/da_tao_tai_khoan.json.

Dùng: python move_created.py <username> [<username> ...]   (hoặc --file danh_sach.txt, mỗi dòng một username)
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

DATA = Path(__file__).resolve().parent / "data"
SRC = DATA / "dang_ky.json"
DST = DATA / "da_tao_tai_khoan.json"


def _read(p: Path) -> list[dict]:
    return json.loads(p.read_text(encoding="utf-8") or "[]") if p.exists() else []


def _write(p: Path, rows: list[dict]) -> None:
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(p)


def main(usernames: set[str]) -> None:
    src, dst = _read(SRC), _read(DST)
    moving = [r for r in src if r["username"] in usernames]
    missing = usernames - {r["username"] for r in moving}
    now = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).isoformat(timespec="seconds")
    # Ghi backup trước, xoá khỏi file đăng ký sau — lỗi giữa chừng thì chỉ bị trùng, không mất
    _write(DST, dst + [{**r, "created_at": now} for r in moving])
    _write(SRC, [r for r in src if r["username"] not in usernames])
    print(f"Đã chuyển {len(moving)} dòng sang {DST.name}; còn lại {len(src) - len(moving)} dòng trong {SRC.name}")
    if missing:
        print("Không thấy trong dang_ky.json:", ", ".join(sorted(missing)))


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["--file"]:
        args = [ln.strip() for ln in Path(args[1]).read_text(encoding="utf-8").splitlines() if ln.strip()]
    if not args:
        sys.exit(__doc__)
    main(set(args))
