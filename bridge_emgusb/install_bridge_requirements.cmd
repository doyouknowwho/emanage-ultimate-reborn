@echo off
setlocal
powershell -ExecutionPolicy Bypass -File "%~dp0install_bridge_requirements.ps1" %*
