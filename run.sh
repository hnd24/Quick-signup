#!/usr/bin/env bash
# Tạo môi trường ảo (lần đầu) rồi chạy server đăng ký nhanh
set -e
cd "$(dirname "$0")"
[ -f .env ] || { echo "Chưa có .env — chạy: cp .env.example .env"; exit 1; }
[ -f units.txt ] || { echo "Chưa có units.txt — chạy: cp units.example.txt units.txt rồi sửa danh sách đơn vị"; exit 1; }
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
exec .venv/bin/python app.py
