@echo off
cd /d %~dp0
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -e ".[test]"
if not exist .env copy .env.example .env
python -m app.cli init-db
echo.
echo Edytuj .env i uruchom: python -m app.cli bot
pause
