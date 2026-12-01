"""Dựng file Excel nhập hàng loạt (Quản lý người dùng → Nhập file Excel) từ data/dang_ky.json.

Dùng: .venv/bin/python build_excel.py
Ra:   data/excel/nhap_<thời gian>.xlsx + danh sách dòng chưa khớp tổ chức (không đưa vào file).
"""

import json
import os
import unicodedata
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from openpyxl import Workbook
from openpyxl.styles import Font

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
TREE = BASE / "reference" / "cay_to_chuc.json"

# Giá trị gán cho mọi tài khoản lấy từ .env (không ghi cứng trong code)
load_dotenv(BASE / ".env")
PASSWORD = os.environ.get("DEFAULT_PASSWORD", "").strip()
ROLE = os.environ.get("DEFAULT_ROLE", "user").strip()
GROUP = os.environ.get("DEFAULT_GROUPS", "").strip()
HEADERS = ["Họ và tên", "Tên đăng nhập", "Email", "Mật khẩu", "Quyền hạn", "Quyền AI Local", "Quyền AI Pro",
           "Local URL", "API Key", "Hỗ trợ Kỹ thuật", "Kỹ năng", "Nhóm", "Tổ chức"]


def fold(text: str) -> str:
    # Bỏ dấu, chữ thường, gộp khoảng trắng để so tên tổ chức
    text = text.replace("đ", "d").replace("Đ", "D")
    text = "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")
    return " ".join(text.lower().split())


def main() -> None:
    if not PASSWORD:
        raise SystemExit("Thiếu DEFAULT_PASSWORD trong .env")
    records = json.loads((DATA / "dang_ky.json").read_text(encoding="utf-8") or "[]")
    orgs = json.loads(TREE.read_text(encoding="utf-8"))["organizations"]
    by_path = {fold(o["path"]): o for o in orgs}
    by_name: dict[str, list] = {}
    for o in orgs:
        by_name.setdefault(fold(o["name"]), []).append(o)

    wb = Workbook()
    ws = wb.active
    ws.title = "Thông tin người dùng"
    ws.append(HEADERS)
    for c in ws[1]:
        c.font = Font(bold=True)

    ok, unmatched = 0, []
    for r in records:
        # Khớp theo đường dẫn đầy đủ, rồi theo tên cấp cuối (chỉ nhận khi tên là duy nhất)
        unit = r["unit"]
        org = by_path.get(fold(unit))
        if not org:
            same = by_name.get(fold(unit.split("/")[-1]), [])
            org = same[0] if len(same) == 1 else None
        if not org:
            unmatched.append(r)
            continue
        ws.append([r["name"], r["username"], r["email"], PASSWORD, ROLE, "Không", "Có",
                   "", "", "Không", "", GROUP, org["path"]])
        ok += 1

    for col, w in zip("ABCDEFGHIJKLM", [24, 20, 38, 11, 9, 9, 9, 6, 6, 9, 6, 12, 60]):
        ws.column_dimensions[col].width = w
    out = DATA / "excel" / f"nhap_{datetime.now(ZoneInfo('Asia/Ho_Chi_Minh')):%Y%m%d_%H%M}.xlsx"
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)

    print(f"{ok} dòng → {out}")
    if unmatched:
        print(f"{len(unmatched)} dòng CHƯA khớp tổ chức (không có trong file, cần xếp tay / tạo tổ chức):")
        for r in unmatched:
            print(f"  {r['username']:<22} {r['name']:<28} đơn vị: {r['unit']}")


if __name__ == "__main__":
    main()
