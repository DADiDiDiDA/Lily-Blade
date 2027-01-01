@echo off
rem ============================================================
rem  pretask wrapper for "Lily-Blade" (TapTap launch)
rem
rem  MFAAvalonia starts the pretask with stdout/stderr NOT redirected,
rem  so every print() in the Python script would be lost. This wrapper
rem  redirects output into __pycache__\pretask_run.log, picks a Python
rem  interpreter that really has the dependencies, and passes the exit
rem  code through unchanged.
rem
rem  NOTE: keep this file ASCII-only. cmd.exe parses batch files using the
rem  console code page, so UTF-8 Chinese comments corrupt the script.
rem
rem  Exit codes:
rem     0   success
rem     21  no usable Python found (missing psutil / pyautogui / cv2 ...)
rem     *   otherwise the Python exit code is passed through unchanged
rem ============================================================
setlocal EnableExtensions
rem unify the log encoding: cmd echo lines + python output both go to the log
rem as UTF-8, otherwise %DATE% (Chinese weekday) is GBK while python is UTF-8
chcp 65001 >nul 2>&1
cd /d "%~dp0"

rem logs live inside __pycache__ : it is gitignored, so runtime files never
rem pollute the repo or the agent directory listing
if not exist "%~dp0__pycache__\" mkdir "%~dp0__pycache__" >nul 2>&1
set "LOG=%~dp0__pycache__\pretask_run.log"

rem keep only the last 7 days of run logs
forfiles /P "%~dp0__pycache__" /M "pretask_run.log*" /D -7 /C "cmd /c del @path" >nul 2>&1

rem keep one rotated copy once the log grows past 2 MB
for %%A in ("%LOG%") do (
    if %%~zA GTR 2097152 move /y "%LOG%" "%LOG%.1" >nul 2>&1
)

>>"%LOG%" echo.
>>"%LOG%" echo ===== %DATE% %TIME% BEGIN  cwd=%CD% =====
>>"%LOG%" echo [%DATE% %TIME%] wrapper=%0

rem ---------- pick an interpreter that really has the deps ----------
set "PYEXE="
for %%C in (python.exe py.exe) do (
    if not defined PYEXE (
        where %%C >nul 2>&1 && %%C -c "import psutil, pyautogui, cv2, numpy, PIL" >nul 2>&1 && set "PYEXE=%%C"
    )
)
if not defined PYEXE (
    for %%D in (
        "%LOCALAPPDATA%\Programs\Python\Python315\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python314\python.exe"
        "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
        "%ProgramFiles%\Python315\python.exe"
        "%ProgramFiles%\Python314\python.exe"
        "%ProgramFiles%\Python313\python.exe"
    ) do (
        if not defined PYEXE if exist %%D (
            %%D -c "import psutil, pyautogui, cv2, numpy, PIL" >nul 2>&1 && set "PYEXE=%%~D"
        )
    )
)

if not defined PYEXE (
    >>"%LOG%" echo [%DATE% %TIME%] ERROR no Python with psutil/pyautogui/cv2/numpy/PIL found
    >>"%LOG%" echo ===== %DATE% %TIME% END rc=21 =====
    exit /b 21
)

>>"%LOG%" echo [%DATE% %TIME%] interpreter=%PYEXE%

rem self test: verify interpreter selection only, never touch TapTap / the game
if defined PRETASK_SELFTEST (
    >>"%LOG%" echo [%DATE% %TIME%] SELFTEST ok, skip real run
    >>"%LOG%" echo ===== %DATE% %TIME% END rc=0 =====
    exit /b 0
)

rem -u / PYTHONIOENCODING: force line buffering and a fixed encoding so the
rem log stays readable and a killed process does not lose the log tail
rem NOTE: do NOT redirect python stdout into the log here. A leftover pretask
rem process would keep the log file handle open (append mode) and make the next
rem run fail to open it, exiting instantly without any log. The Python script
rem appends each line to pretask_run.log itself (open/write/close per line).
set "PYTHONUNBUFFERED=1"
set "PYTHONIOENCODING=utf-8"
"%PYEXE%" -u "%~dp0launch_taptap_lily_blade.py"
set "RC=%ERRORLEVEL%"

>>"%LOG%" echo ===== %DATE% %TIME% END rc=%RC% =====
exit /b %RC%
