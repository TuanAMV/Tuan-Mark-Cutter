@echo off
setlocal
pushd "%~dp0" || exit /b 1
where py.exe >nul 2>nul
if errorlevel 1 (
    python -m venv build\venv
) else (
    py -3.11 -m venv build\venv
)
if errorlevel 1 goto fail
set "POTCUT_PY=build\venv\Scripts\python.exe"
set "POTCUT_WHEELS="
if exist "vendor\wheels\*.whl" set "POTCUT_WHEELS=--no-index --find-links vendor\wheels"
"%POTCUT_PY%" -m pip install --disable-pip-version-check %POTCUT_WHEELS% -r requirements-build.txt
if errorlevel 1 goto fail
"%POTCUT_PY%" build.py
if errorlevel 1 goto fail
popd
exit /b 0
:fail
popd
exit /b 1
