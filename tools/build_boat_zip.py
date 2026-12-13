"""Package the Windows executable, USB firmware and dated watch plan."""
from pathlib import Path
import hashlib
import tempfile
import zipfile

root = Path(__file__).resolve().parents[1]
out = root / 'dist/SunFast3300-AIS-bord-PC-2026-12-13.zip'
exe = root / 'dist/SunFast3300-AIS.exe'
firmware = root / 'firmware-e1001/ais_usb'
source = (firmware / 'ais_usb.ino').read_bytes()
sketches = Path(tempfile.gettempdir()) / 'arduino/sketches'
candidates = sorted(sketches.glob('*/ais_usb.ino.bin'),
                    key=lambda path: path.stat().st_mtime, reverse=True)
binary = candidates[0] if candidates else None
if binary and binary.stat().st_mtime >= (firmware / 'ais_usb.ino').stat().st_mtime:
    firmware_bin = binary.read_bytes()
    merged_path = binary.with_name('ais_usb.ino.merged.bin')
    merged_bin = merged_path.read_bytes() if merged_path.exists() else None
else:
    previous = root / 'dist/SunFast3300-AIS-bord-2026-11-10.zip'
    if not previous.exists():
        raise SystemExit('Recompiler ais_usb avant de créer l’archive.')
    with zipfile.ZipFile(previous) as old:
        if old.read('firmware_usb/ais_usb.ino') != source:
            raise SystemExit('Firmware modifié depuis la dernière compilation.')
        firmware_bin = old.read('firmware_usb/ais_usb.ino.bin')
        merged_bin = (old.read('firmware_usb/ais_usb.ino.merged.bin')
                      if 'firmware_usb/ais_usb.ino.merged.bin' in old.namelist() else None)

contents = {
    'SunFast3300-AIS.exe': exe.read_bytes(),
    'Demarrer.cmd': b'@echo off\r\ncd /d "%~dp0"\r\n"%~dp0SunFast3300-AIS.exe" %*\r\npause\r\n',
    'Demarrer_PC.cmd': b'@echo off\r\ncd /d "%~dp0"\r\n"%~dp0SunFast3300-AIS.exe" --no-screen %*\r\npause\r\n',
    'Essai_PC.cmd': b'@echo off\r\ncd /d "%~dp0"\r\n"%~dp0SunFast3300-AIS.exe" --no-screen --demo %*\r\npause\r\n',
    'Essai_E1001.cmd': b'@echo off\r\ncd /d "%~dp0"\r\n"%~dp0SunFast3300-AIS.exe" --demo %*\r\npause\r\n',
    'Ports.cmd': b'@echo off\r\ncd /d "%~dp0"\r\n"%~dp0SunFast3300-AIS.exe" --list-ports\r\npause\r\n',
    'BOAT_SETUP.md': (root / 'BOAT_SETUP.md').read_bytes(),
    'Terminus-LICENSE.txt': (root / 'src/ais_race/Terminus-LICENSE.txt').read_bytes(),
    'config/crew.json': (root / 'config/quarts_sydney_hobart_2026.json').read_bytes(),
    'config/watchlist.json': (root / 'config/watchlist_defaults.json').read_bytes(),
    'firmware_usb/ais_usb.ino': source,
    'firmware_usb/driver.h': (firmware / 'driver.h').read_bytes(),
    'firmware_usb/terminus_font.h': (firmware / 'terminus_font.h').read_bytes(),
    'firmware_usb/ais_usb.ino.bin': firmware_bin,
}
if merged_bin is not None:
    contents['firmware_usb/ais_usb.ino.merged.bin'] = merged_bin
contents['SHA256SUMS.txt'] = ''.join(
    f'{hashlib.sha256(data).hexdigest()}  {name}\n'
    for name, data in sorted(contents.items())).encode('ascii')

out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
    for name, data in contents.items():
        archive.writestr(name, data)
with zipfile.ZipFile(out) as archive:
    if bad := archive.testzip():
        raise SystemExit(f'Archive endommagée : {bad}')
print(out, out.stat().st_size, 'octets ;', len(contents), 'fichiers ; aucun mot de passe ni jeton.')
