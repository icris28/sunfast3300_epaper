"""Rebuild the Windows boat executable from the repository sources."""
from pathlib import Path
import os
import subprocess
import sys

root = Path(__file__).resolve().parents[1]
source = root / 'src/ais_race'
entry = root / 'tools/boat_entry.py'
command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--onefile',
           '--console', '--name', 'SunFast3300-AIS', '--paths', str(root/'src'),
           '--add-data', str(source/'display.html') + os.pathsep + 'ais_race',
           '--add-data', str(source/'Terminus-Bold.woff2') + os.pathsep + 'ais_race',
           '--add-data', str(source/'static') + os.pathsep + 'ais_race/static',
           '--distpath', str(root/'dist'), '--workpath', str(root/'build/pyinstaller'),
           '--specpath', str(root/'build'), str(entry)]
subprocess.run(command, cwd=root, check=True)
