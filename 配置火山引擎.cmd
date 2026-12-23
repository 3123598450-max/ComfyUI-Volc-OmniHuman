@echo off
setlocal
pushd "%~dp0"
for %%P in ("..\..\.venv\Scripts\python.exe" "..\..\venv\Scripts\python.exe" "..\..\..\python_embeded\python.exe" "..\..\..\python\python.exe") do (
 if exist "%%~P" (
  "%%~P" configure.py
  goto done
 )
)
python configure.py
:done
if errorlevel 1 pause
popd
