@echo off
rem ============================================================
rem  zotero-pdf2zh 后端服务一键启动脚本
rem  本脚本可放在任意位置（桌面、开始菜单、其它盘）双击运行，
rem  内部全部使用绝对路径，不依赖“当前目录”。
rem  如果移动了 server.py 所在目录，只需改动下面的 SERVER_DIR。
rem  注意：本文件用 GBK(ANSI) 编码保存，请勿另存为 UTF-8，
rem        否则中文提示会显示成乱码（但脚本仍能正常运行）。
rem ============================================================
setlocal EnableExtensions EnableDelayedExpansion
title zotero-pdf2zh server

rem ---------------------- 配置区 ----------------------
set "SERVER_DIR=E:\docker\zotero\server\server"
set "SERVER_PY=server.py"
set "DEFAULT_PORT=8890"
rem ---------------------------------------------------

rem 1. 检查服务主程序是否存在
if not exist "%SERVER_DIR%\%SERVER_PY%" (
    echo [错误] 找不到服务主程序：
    echo        %SERVER_DIR%\%SERVER_PY%
    echo.
    echo 请用记事本打开本脚本，把 SERVER_DIR 改成 server.py 所在的绝对路径。
    echo.
    pause
    exit /b 1
)

rem 2. 切换到服务目录（部分功能依赖工作目录）
pushd "%SERVER_DIR%" 2>nul
if errorlevel 1 (
    cd /d "%SERVER_DIR%" 2>nul
    if errorlevel 1 (
        echo [错误] 无法进入目录：%SERVER_DIR%
        pause
        exit /b 1
    )
)

rem 3. 找一个已装好依赖（flask/toml/pypdf/PyMuPDF）的 Python 解释器
set "PY="
set "PY_CHECK=import flask, toml, pypdf, fitz"

rem 3.1 首选：本机 miniconda（与翻译环境相互独立，最稳妥）
if not defined PY call :try_python "D:\app\miniconda\python.exe"

rem 3.2 其次：PATH 中的 python
if not defined PY (
    for /f "usebackq delims=" %%P in (`where python 2^>nul`) do (
        if not defined PY call :try_python "%%~P"
    )
)

rem 3.3 再次：py 启动器指向的解释器
if not defined PY (
    for /f "usebackq delims=" %%P in (`py -3 -c "import sys;print(sys.executable)" 2^>nul`) do (
        if not defined PY call :try_python "%%~P"
    )
)

rem 3.4 兜底：本服务目录下的虚拟环境（服务自动升级时不宜用它们跑服务）
if not defined PY call :try_python "%SERVER_DIR%\zotero-pdf2zh-next-venv\Scripts\python.exe"
if not defined PY call :try_python "%SERVER_DIR%\zotero-pdf2zh-venv\Scripts\python.exe"

if not defined PY (
    echo [错误] 没有找到已安装依赖（flask / toml / pypdf / PyMuPDF）的 Python。
    echo.
    echo 解决办法，任选其一：
    echo   1. 命令行执行：pip install -r "%SERVER_DIR%\requirements.txt"
    echo   2. 用记事本打开本脚本，在 3.1 位置加上你的 python.exe 绝对路径
    echo.
    pause
    exit /b 1
)

rem 4. 解析 --port 参数，仅用于启动前的友好提示
set "PORT=%DEFAULT_PORT%"
if not "%*"=="" (
    set "PREV="
    for %%A in (%*) do (
        if /i "!PREV!"=="--port" set "PORT=%%A"
        set "PREV=%%A"
    )
)

echo ============================================================
echo   zotero-pdf2zh 后端服务
echo ------------------------------------------------------------
echo   服务目录 : %SERVER_DIR%
echo   Python   : %PY%
echo   监控页面 : http://127.0.0.1:%PORT%/
echo   健康检查 : http://127.0.0.1:%PORT%/health
echo   插件地址 : http://127.0.0.1:%PORT%
echo ------------------------------------------------------------
echo   翻译期间请不要关闭本窗口，按 Ctrl+C 可停止服务
echo ============================================================
echo.

rem 5. 启动服务（%* 透传参数，例如 start_server.bat --port 8891）
"%PY%" "%SERVER_DIR%\%SERVER_PY%" %*
set "EXITCODE=%ERRORLEVEL%"

echo.
if "%EXITCODE%"=="0" (
    echo 服务已正常退出。
) else (
    echo [错误] 服务异常退出，退出码：%EXITCODE%
    echo 请把本窗口的全部输出复制到 txt 文件，便于排查问题。
)
echo.
pause
popd 2>nul
endlocal
exit /b %EXITCODE%

rem ------------------------------------------------------------
rem :try_python  python.exe 绝对路径
rem   路径存在且能 import 全部依赖时，把路径写入 PY
rem ------------------------------------------------------------
:try_python
set "_cand=%~1"
if not exist "%_cand%" goto :eof
"%_cand%" -c "%PY_CHECK%" >nul 2>&1
if errorlevel 1 goto :eof
set "PY=%_cand%"
goto :eof