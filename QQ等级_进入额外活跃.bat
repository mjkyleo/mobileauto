@echo off
chcp 65001 >nul
cd /d "%~dp0"
title QQ等级加速 - 进入额外活跃

set PYTHONPATH=%~dp0src
rem 可选：设置手机 IP:7912
rem set MOBILEAUTO_ADDRESS=192.168.1.10:7912
if not defined QQ_LEVEL_MAX_STEPS set QQ_LEVEL_MAX_STEPS=90

echo ============================================
echo  QQ等级加速：启动QQ - 头像 - 等级 - 额外活跃
echo  当前只做入口导航，不执行具体任务
echo  实时日志：runtime\qq_level_live.log
echo ============================================

if not exist runtime mkdir runtime
if not exist runtime\debug_clicks mkdir runtime\debug_clicks

python -u -m mobileauto.qq_level_runner

echo.
echo 脚本已停止。日志在 runtime\qq_level_live.log
pause
