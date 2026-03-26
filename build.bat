@echo off
echo Installing PyInstaller...
pip install -r requirements-build.txt

echo.
echo Building git-pat-migrator.exe...
pyinstaller --onefile --windowed --name git-pat-migrator git-pat-migrator.py

echo.
echo Done! Output: dist\git-pat-migrator.exe
pause
