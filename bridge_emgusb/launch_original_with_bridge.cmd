@echo off
setlocal
powershell -ExecutionPolicy Bypass -File "%~dp0launch_original_with_bridge.ps1" %*
