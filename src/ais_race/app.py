"""Entry point for the desktop simulation."""

from __future__ import annotations

import argparse
import json
import math
import time
import webbrowser
from pathlib import Path

from .core import RaceEngine
from .crew import Crew
from .device_server import DeviceSnapshotServer, load_or_create_token
from .server import SnapshotServer
from .simulator import FleetSimulator
from .watchlist import Watchlist
from .weather import next_releases


def detected_targets(targets):
    return [{"mmsi": f"{boat.mmsi:09d}", "name": boat.name} for boat in targets]


def ingest_watched(engine, own, targets, watchlist):
    selected = {int(mmsi) for mmsi in watchlist.get()}
    engine.retain_targets(selected)
    engine.ingest(own, [boat for boat in targets if boat.mmsi in selected])
    return {**engine.snapshot(selected), "weather": next_releases()}


def main() -> None:
    parser = argparse.ArgumentParser(description="Sun Fast 3300 AIS / virtual E1001")
    parser.add_argument("--speed", type=float, default=1, help="Simulation seconds per real second (default: 1)")
    parser.add_argument("--port", type=int, default=8765, help="Local JSON HTTP port (default: 8765)")
    parser.add_argument("--no-server", action="store_true", help="Disable local JSON endpoint")
    parser.add_argument("--no-browser", action="store_true", help="Do not open the display in a browser")
    parser.add_argument("--device-port", type=int, metavar="PORT",
                        help="Enable read-only E1001 feed on the local network")
    parser.add_argument("--device-token-file", type=Path,
                        default=Path(__file__).resolve().parents[2] / "config" / "device_token.txt",
                        help="Local token file for the E1001 feed")
    parser.add_argument("--tk", action="store_true", help="Use optional Tkinter window instead of browser")
    parser.add_argument("--headless", type=int, metavar="SECONDS", help="Run without window and print final JSON")
    parser.add_argument("--watchlist", type=Path,
                        default=Path(__file__).resolve().parents[2] / "config" / "watchlist.json",
                        help="Persistent MMSI watchlist JSON")
    parser.add_argument("--crew", type=Path,
                        default=Path(__file__).resolve().parents[2] / "config" / "crew.json",
                        help="Persistent crew roster and Iridium times")
    args = parser.parse_args()
    if not math.isfinite(args.speed) or not 0 < args.speed <= 100:
        parser.error("--speed must be finite and between 0 and 100")
    if args.device_port is not None and not 1 <= args.device_port <= 65535:
        parser.error("--device-port must be between 1 and 65535")
    if args.device_port == args.port:
        parser.error("--device-port must differ from --port")
    sim, engine = FleetSimulator(), RaceEngine()
    watchlist = Watchlist(args.watchlist)
    crew = Crew(args.crew)
    own, targets = sim.observations()
    snapshot = {**ingest_watched(engine, own, targets, watchlist), "crew": crew.get()}

    def make_server():
        try:
            return SnapshotServer(port=args.port, watchlist=watchlist, crew=crew)
        except OSError:
            parser.error(f"Port {args.port} déjà occupé. Arrêter l'ancien simulateur ou utiliser --port N.")

    if args.headless is not None:
        if args.headless < 0:
            parser.error("--headless must be nonnegative")
        for _ in range(args.headless):
            own, targets = sim.step(args.speed)
            snapshot = {**ingest_watched(engine, own, targets, watchlist), "crew": crew.get()}
        print(json.dumps(snapshot, indent=2))
        return

    def make_device_server():
        if args.device_port is None:
            return None
        try:
            token = load_or_create_token(args.device_token_file)
            device = DeviceSnapshotServer(token, port=args.device_port)
            device.update(snapshot)
            device.start()
            return device
        except (OSError, ValueError) as error:
            parser.error(f"Flux E1001 indisponible : {error}")

    if args.tk:
        import tkinter as tk
        from .ui import Display

        root = tk.Tk()
        display = Display(root, None)
        server = None if args.no_server else make_server()
        if server:
            server.start()
        device_server = make_device_server()

        def tick():
            own, targets = sim.step(args.speed)
            snapshot = {**ingest_watched(engine, own, targets, watchlist), "crew": crew.get()}
            display.update(snapshot)
            if server:
                server.update(snapshot, detected_targets(targets))
            if device_server:
                device_server.update(snapshot)
            root.after(1000, tick)

        def close():
            if server:
                server.close()
            if device_server:
                device_server.close()
            root.destroy()

        root.protocol("WM_DELETE_WINDOW", close)
        display.update(snapshot)
        tick()
        root.mainloop()
        return

    if args.no_server:
        parser.error("--no-server requires --tk")
    server = make_server()
    server.update(snapshot, detected_targets(targets))
    server.start()
    device_server = make_device_server()
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Afficheur E1001 virtuel : {url}  (Ctrl+C pour arrêter)", flush=True)
    if device_server:
        print(f"Flux E1001 actif sur le port {args.device_port}", flush=True)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(1)
            own, targets = sim.step(args.speed)
            snapshot = {**ingest_watched(engine, own, targets, watchlist), "crew": crew.get()}
            server.update(snapshot, detected_targets(targets))
            if device_server:
                device_server.update(snapshot)
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
        if device_server:
            device_server.close()


if __name__ == "__main__":
    main()
