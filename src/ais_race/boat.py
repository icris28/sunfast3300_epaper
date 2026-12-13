"""Offline boat PC: NGW-1 USB -> AIS engine -> E1001 USB CDC."""
from __future__ import annotations

import argparse
import json
import sys
import threading
import time
import webbrowser
from dataclasses import replace
from pathlib import Path

import serial
from serial.tools import list_ports

from .core import RaceEngine, Observation
from .crew import Crew
from .device_server import compact_snapshot
from .nmea import NMEAFeed
from .server import SnapshotServer
from .watchlist import DEFAULT_BOAT_MMSI, DEFAULT_BOAT_NAMES, Watchlist
from .weather import next_releases


def ports() -> list[dict[str, str]]:
    return [{"port": p.device, "description": p.description} for p in list_ports.comports()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Sun Fast 3300 - AIS hors ligne par USB")
    parser.add_argument("--ngw-port", help="Port COM de l'Actisense NGW-1")
    parser.add_argument("--screen-port", help="Port COM de l'écran E1001")
    parser.add_argument("--ngw-baud", type=int)
    parser.add_argument("--port", type=int, default=8765, help="Port du navigateur local")
    parser.add_argument("--list-ports", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--demo", action="store_true", help="Données fictives pour essai USB sans Actisense")
    parser.add_argument("--no-screen", action="store_true", help="Affichage sur le PC seul, sans E1001")
    args = parser.parse_args()
    if args.list_ports:
        for item in ports():
            print(f"{item['port']}: {item['description']}")
        return
    config_path = Path.cwd() / "config" / "ports.json"
    saved = json.loads(config_path.read_text(encoding="utf-8")) if config_path.exists() else {}
    args.ngw_port = args.ngw_port or saved.get("ngw_port")
    args.screen_port = args.screen_port or saved.get("screen_port")
    args.ngw_baud = args.ngw_baud or saved.get("ngw_baud", 4800)
    if (not args.screen_port and not args.no_screen) or (not args.ngw_port and not args.demo):
        print("Ports USB détectés :")
        for item in ports():
            print(f"{item['port']}: {item['description']}")
        if not sys.stdin.isatty():
            parser.error("Indiquer --ngw-port et --screen-port, ou --no-screen/--demo")
        if not args.ngw_port and not args.demo:
            args.ngw_port = input("Port COM Actisense NGW-1 : ").strip().upper()
        if not args.screen_port and not args.no_screen:
            args.screen_port = input("Port COM écran E1001 : ").strip().upper()
        if (not args.screen_port and not args.no_screen) or (not args.ngw_port and not args.demo):
            parser.error("Port COM requis pour la source de données ou l'écran actif")
        config_path.parent.mkdir(parents=True, exist_ok=True)
        config_path.write_text(json.dumps({"ngw_port": args.ngw_port,
            "screen_port": args.screen_port, "ngw_baud": args.ngw_baud}, indent=2)+"\n",encoding="utf-8")
        print(f"Ports mémorisés dans {config_path}",flush=True)
    if args.ngw_port and args.screen_port and not args.no_screen and args.ngw_port.upper() == args.screen_port.upper():
        parser.error("L'Actisense et l'écran doivent avoir deux ports distincts")

    home = Path.cwd()
    config = home / "config"
    watchlist, crew = Watchlist(config / "watchlist.json", DEFAULT_BOAT_MMSI), Crew(config / "crew.json")
    feed, feed_lock = NMEAFeed(), threading.Lock()
    engine, last_ingested = RaceEngine(), {}
    from .simulator import FleetSimulator
    test_mode = threading.Event()
    if args.demo:
        test_mode.set()

    def set_test_mode(enabled: bool) -> bool:
        if not enabled and not args.ngw_port:
            raise ValueError("Configurer le port Actisense avant de quitter le mode test.")
        if enabled:
            test_mode.set()
        else:
            test_mode.clear()
        return test_mode.is_set()

    def read_ngw():
        while True:
            try:
                with serial.Serial(args.ngw_port, args.ngw_baud, timeout=1) as port:
                    print(f"Actisense connecté : {args.ngw_port}", flush=True)
                    while True:
                        line = port.readline().decode("ascii", errors="ignore")
                        if line:
                            with feed_lock:
                                feed.ingest(line)
            except (serial.SerialException, OSError) as exc:
                print(f"Actisense déconnecté : {exc}; nouvel essai dans 5 s", flush=True)
                time.sleep(5)

    def send_screen():
        while True:
            try:
                with serial.Serial(args.screen_port, 115200, timeout=8, write_timeout=10) as port:
                    print(f"E1001 connecté : {args.screen_port}", flush=True)
                    time.sleep(2)  # Give the CDC device time to boot after opening the port.
                    last_sent = 0.0
                    while True:
                        if time.monotonic() - last_sent < 30:
                            time.sleep(0.25)
                            continue
                        with snapshot_lock:
                            payload = compact_snapshot(snapshot)
                        line = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("ascii") + b"\n"
                        if len(line) > 65536:
                            raise ValueError("Snapshot USB trop volumineux")
                        port.write(line)
                        port.flush()
                        deadline = time.monotonic() + 12
                        while time.monotonic() < deadline:
                            answer = port.readline().strip()
                            if answer == b"OK":
                                break
                            if answer == b"ERREUR":
                                raise serial.SerialException("snapshot refusé par l'écran")
                        else:
                            raise serial.SerialException("pas de confirmation USB de l'écran")
                        print("E1001 : données reçues et affichées", flush=True)
                        last_sent = time.monotonic()
            except (serial.SerialException, OSError, ValueError) as exc:
                print(f"E1001 déconnecté : {exc}; nouvel essai dans 5 s", flush=True)
                time.sleep(5)

    if args.ngw_port:
        threading.Thread(target=read_ngw, daemon=True).start()
    try:
        server = SnapshotServer(port=args.port, watchlist=watchlist, crew=crew,
                                mode_get=test_mode.is_set, mode_set=set_test_mode)
    except OSError as exc:
        parser.error(f"Port navigateur {args.port} occupé : {exc}")
    snapshot_lock = threading.Lock()
    snapshot = {"schema": 1, "targets": [], "own": None, "weather": next_releases(),
                "crew": crew.get(), "source_status": "DEMO AIS" if args.demo else "GPS EN ATTENTE",
                "test_mode": args.demo, "timestamp": time.time()}
    server.update(snapshot)
    server.start()
    if not args.no_screen:
        threading.Thread(target=send_screen, daemon=True).start()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Contrôle local : {url}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        previous_mode = None
        simulator = None
        while True:
            now = time.time()
            demo = test_mode.is_set()
            if demo != previous_mode:
                engine, last_ingested = RaceEngine(), {}
                simulator = FleetSimulator() if demo else None
                previous_mode = demo
            if simulator:
                own, targets = simulator.step(1)
                own = Observation(own.mmsi, own.name, own.lat, own.lon, own.sog, own.cog, now)
                targets = [Observation(t.mmsi, t.name, t.lat, t.lon, t.sog, t.cog, now)
                           for t in targets]
                status = "DEMO AIS"
            else:
                with feed_lock:
                    own, targets = feed.current(now)
                    seen, ais_seen = feed.sentences, feed.ais_seen
                targets = [replace(t, name=DEFAULT_BOAT_NAMES[t.mmsi])
                           if t.name == f"MMSI {t.mmsi:09d}" and t.mmsi in DEFAULT_BOAT_NAMES
                           else t for t in targets]
                status = "GPS EN ATTENTE" if own is None else (
                    "AIS NON RECU" if now - ais_seen > 180 else "DONNEES A JOUR")
                if not seen:
                    status = "ACTISENSE EN ATTENTE"
            selected = ({boat.mmsi for boat in targets} if demo else
                        {int(m) for m in watchlist.get()})
            engine.retain_targets(selected)
            if own:
                own = Observation(own.mmsi, own.name, own.lat, own.lon, own.sog, own.cog, now)
                fresh = [t for t in targets if t.mmsi in selected
                         and t.timestamp > last_ingested.get(t.mmsi, -1)]
                for target in fresh:
                    last_ingested[target.mmsi] = target.timestamp
                engine.ingest(own, fresh)
                next_snapshot = engine.snapshot(selected)
            else:
                next_snapshot = {"schema": 1, "timestamp": now, "own": None, "targets": [], "units": {}}
            next_snapshot.update(weather=next_releases(), crew=crew.get(),
                                 source_status=status, test_mode=demo)
            with snapshot_lock:
                snapshot = next_snapshot
            server.update(snapshot, [] if demo else
                          [{"mmsi": f"{t.mmsi:09d}", "name": t.name} for t in targets])
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()


if __name__ == "__main__":
    main()
