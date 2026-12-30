@echo off
chcp 65001 >nul
cd /d "%~dp0.."
echo 正在启动 MC 玩家上线通知服务...
python -m mc_notifier --config config.json
pause
