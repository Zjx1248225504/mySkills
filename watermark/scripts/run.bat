@echo off
REM =============================================================================
REM watermark skill 启动脚本 (Windows)
REM 自动检测 CPU 架构，调用匹配的二进制文件。
REM 所有命令行参数原样透传给 watermark 二进制。
REM =============================================================================
setlocal enabledelayedexpansion

set "SCRIPT_DIR=%~dp0"
set "ASSETS_DIR=%SCRIPT_DIR%..\assets"

REM --- 检测 CPU 架构 ---
REM 优先使用 PROCESSOR_ARCHITECTURE 环境变量
REM AMD64 = 64位, x86 = 32位
if /i "%PROCESSOR_ARCHITECTURE%"=="AMD64" (
    set "ARCH=amd64"
) else if /i "%PROCESSOR_ARCHITECTURE%"=="x86" (
    REM 在 32 位进程运行于 64 位系统时，检查 PROCESSOR_ARCHITEW6432
    if defined PROCESSOR_ARCHITEW6432 (
        set "ARCH=amd64"
    ) else (
        set "ARCH=386"
    )
) else (
    set "ARCH=amd64"
)

set "BINARY=%ASSETS_DIR%\watermark-windows-%ARCH%.exe"

if not exist "%BINARY%" (
    echo ERROR: 找不到匹配的二进制文件: %BINARY%
    echo 请确认 skill\assets\ 目录中包含对应平台的制品。
    exit /b 1
)

"%BINARY%" %*
exit /b %ERRORLEVEL%
