@echo off
title PAC · KEYRA Prototype
cd /d "%~dp0"
echo Starting PAC · KEYRA Prototype on http://127.0.0.1:8030 ...
set KEYRA_AUTO_SEED=0
set KEYRA_CHAT_MODEL=gpt-oss:20b
python -m uvicorn main:app --app-dir backend\app --host 127.0.0.1 --port 8030
pause
