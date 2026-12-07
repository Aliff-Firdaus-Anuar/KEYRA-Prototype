@echo off
title KEYRA V3 - Glenmarie Property Operating System
cd /d "%~dp0"
echo Starting KEYRA V3 on http://127.0.0.1:8030 ...
set KEYRA_AUTO_SEED=1
python -m uvicorn main:app --app-dir backend\app --host 127.0.0.1 --port 8030
pause
