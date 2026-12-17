@echo off
setlocal EnableExtensions EnableDelayedExpansion

set "PROJECT_DIR=%~dp0"

REM Find Python.
REM PYTHON_CMD holds the executable (a full path, or a bare command like "py"
REM or "python" resolved via PATH). PYTHON_ARGS holds any launcher flags (e.g.
REM "-3.13" for the py launcher). Keeping them separate lets every launch quote
REM "%PYTHON_CMD%" so paths with spaces (like OneDrive\Desktop\coding projects)
REM work cleanly.
set "PYTHON313=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
set "PYTHON312=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
set "PYTHON_CMD="
set "PYTHON_ARGS="

if defined HIMAWARI_PYTHON (
    "%HIMAWARI_PYTHON%" --version >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=%HIMAWARI_PYTHON%"
)

if not defined PYTHON_CMD (
    if exist "%PROJECT_DIR%.venv\Scripts\python.exe" set "PYTHON_CMD=%PROJECT_DIR%.venv\Scripts\python.exe"
)

if not defined PYTHON_CMD (
    if exist "%PYTHON313%" set "PYTHON_CMD=%PYTHON313%"
)

if not defined PYTHON_CMD (
    if exist "%PYTHON312%" set "PYTHON_CMD=%PYTHON312%"
)

if not defined PYTHON_CMD (
    py -3.13 --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py"
        set "PYTHON_ARGS=-3.13"
    )
)

if not defined PYTHON_CMD (
    py -3.12 --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py"
        set "PYTHON_ARGS=-3.12"
    )
)

if not defined PYTHON_CMD (
    py -3 --version >nul 2>&1
    if not errorlevel 1 (
        set "PYTHON_CMD=py"
        set "PYTHON_ARGS=-3"
    )
)

if not defined PYTHON_CMD (
    python --version >nul 2>&1
    if not errorlevel 1 set "PYTHON_CMD=python"
)

if not defined PYTHON_CMD (
    echo ERROR: No Python 3 executable found.
    echo Install Python 3.12 or 3.13 from https://www.python.org/downloads/
    pause
    exit /b 1
)

REM No arguments = interactive menu
set "INTERACTIVE=0"
if "%~1"=="" (
    set "INTERACTIVE=1"
    goto menu
)

REM With arguments - shift action token, forward remaining args, and exit cleanly
set "ACTION=%~1"
set "EXTRA_ARGS="
:collect_extra_args
shift
if "%~1"=="" goto dispatch_action
set "EXTRA_ARGS=!EXTRA_ARGS! "%~1""
goto collect_extra_args

:dispatch_action
if /i "%ACTION%"=="install-reqs" goto install_reqs
if /i "%ACTION%"=="install" goto install_reqs
if /i "%ACTION%"=="quick-fix" goto quick_fix
if /i "%ACTION%"=="fix" goto quick_fix
if /i "%ACTION%"=="check-env" goto check_env
if /i "%ACTION%"=="doctor" goto check_env
if /i "%ACTION%"=="check" goto check_env
if /i "%ACTION%"=="cli" goto run_cli
if /i "%ACTION%"=="gui" goto run_gui
if /i "%ACTION%"=="simple" goto run_simple
if /i "%ACTION%"=="tui" goto run_tui
if /i "%ACTION%"=="help" goto help
if /i "%ACTION%"=="-h" goto help
if /i "%ACTION%"=="--help" goto help

echo Unknown action: %ACTION%
echo Run "himawari.bat help" for usage.
exit /b 1

:menu
title Himawari-8/9 Low-RAM HSD Processor - Launcher
cls
echo.
echo  =======================================================================
echo    HIMAWARI-8/9 LOW-RAM HSD PROCESSOR  -  WINDOWS STUDIO LAUNCHER
echo  =======================================================================
echo    Python: %PYTHON_CMD% %PYTHON_ARGS%
echo  -----------------------------------------------------------------------
echo.
echo    INTERFACES
echo      [1]  Full Desktop GUI      All controls, presets, map & history
echo      [2]  Simple Desktop GUI    Streamlined quick image ^& timelapse
echo      [3]  Terminal UI (TUI)     Keyboard dashboard in your console
echo      [4]  Command Line (CLI)    Guided text menu ^& scripting mode
echo.
echo    MAINTENANCE ^& SETUP
echo      [5]  Check Environment     Run package, overlay ^& path doctor
echo      [6]  Quick Fix             Auto-repair packages ^& overlay data
echo      [7]  Install Requirements  First-time dependency setup
echo.
echo      [0]  Exit
echo  -----------------------------------------------------------------------
echo.

choice /c 12345670 /n /m "  Select an option [0-7]: "
if errorlevel 8 exit /b 0
if errorlevel 7 goto install_reqs
if errorlevel 6 goto quick_fix
if errorlevel 5 goto check_env
if errorlevel 4 goto run_cli
if errorlevel 3 goto run_tui
if errorlevel 2 goto run_simple
if errorlevel 1 goto run_gui
goto menu

:install_reqs
echo Installing requirements...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%install_requirements.py" %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
pause
goto menu

:quick_fix
echo Running Quick Fix...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%check_environment.py" --fix %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
pause
goto menu

:check_env
echo Checking environment...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%check_environment.py" %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
pause
goto menu

:run_cli
if not exist "%PROJECT_DIR%himawari_cli.py" (
    echo ERROR: himawari_cli.py not found in "%PROJECT_DIR%"
    if "%INTERACTIVE%"=="0" exit /b 1
    pause
    goto menu
)
echo Launching CLI...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%himawari_cli.py" %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
pause
goto menu

:run_gui
if defined HIMAWARI_SCRIPT (
    if exist "%HIMAWARI_SCRIPT%" (
        echo Launching Full GUI...
        "%PYTHON_CMD%" %PYTHON_ARGS% "%HIMAWARI_SCRIPT%" %EXTRA_ARGS%
        set "EXIT_CODE=!ERRORLEVEL!"
        if "%INTERACTIVE%"=="0" exit /b !EXIT_CODE!
        if not "!EXIT_CODE!"=="0" pause
        goto menu
    )
)
if exist "%PROJECT_DIR%himawari_lowram_processor.py" (
    echo Launching Full GUI...
    "%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%himawari_lowram_processor.py" %EXTRA_ARGS%
    set "EXIT_CODE=%ERRORLEVEL%"
    if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
    if not "%EXIT_CODE%"=="0" pause
    goto menu
)
REM Fallback for a renamed working copy (himawari_lowram_processor_claude.py).
if exist "%PROJECT_DIR%himawari_lowram_processor_claude.py" (
    echo Launching Full GUI...
    "%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%himawari_lowram_processor_claude.py" %EXTRA_ARGS%
    set "EXIT_CODE=%ERRORLEVEL%"
    if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
    if not "%EXIT_CODE%"=="0" pause
    goto menu
)
echo ERROR: Could not find GUI script in "%PROJECT_DIR%"
if "%INTERACTIVE%"=="0" exit /b 1
pause
goto menu

:run_simple
if not exist "%PROJECT_DIR%himawari_lowram_simple.py" (
    echo ERROR: himawari_lowram_simple.py not found in "%PROJECT_DIR%"
    if "%INTERACTIVE%"=="0" exit /b 1
    pause
    goto menu
)
echo Launching Simple GUI...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%himawari_lowram_simple.py" %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
if not "%EXIT_CODE%"=="0" pause
goto menu

:run_tui
if not exist "%PROJECT_DIR%himawari_tui.py" (
    echo ERROR: himawari_tui.py not found in "%PROJECT_DIR%"
    if "%INTERACTIVE%"=="0" exit /b 1
    pause
    goto menu
)
echo Launching TUI...
"%PYTHON_CMD%" %PYTHON_ARGS% "%PROJECT_DIR%himawari_tui.py" %EXTRA_ARGS%
set "EXIT_CODE=%ERRORLEVEL%"
if "%INTERACTIVE%"=="0" exit /b %EXIT_CODE%
if not "%EXIT_CODE%"=="0" pause
goto menu

:help
echo Usage: himawari [action] [args...]
echo.
echo Actions:
echo   gui           Run the Full Graphical User Interface
echo   simple        Run the Simple Graphical User Interface
echo   tui           Run the Text User Interface (curses)
echo   cli           Run the Command-Line Interface (forwards extra args)
echo   check-env     Check Python environment (doctor)
echo   quick-fix     Auto-repair Python environment
echo   install-reqs  Install Python requirements
echo   help          Show this help
echo.
if "%INTERACTIVE%"=="0" exit /b 0
pause
goto menu
