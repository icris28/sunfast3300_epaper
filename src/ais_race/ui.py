"""Tkinter preview of the 800 x 480 monochrome E1001 screen."""

from __future__ import annotations

import tkinter as tk
from datetime import datetime, timezone
from math import ceil


WIDTH, HEIGHT = 800, 480
PAGES = ("LISTE", "GRAPHIQUES", "DETAIL")
INK, PAPER, MUTED = "#000000", "#ffffff", "#555555"


class Display:
    def __init__(self, root: tk.Tk, on_step) -> None:
        self.root = root
        self.on_step = on_step
        self.page = 0
        self.selected = 0
        self.snapshot: dict | None = None
        root.title("Sun Fast 3300 · E1001 virtuel 800×480")
        root.resizable(False, False)
        self.canvas = tk.Canvas(root, width=WIDTH, height=HEIGHT, bg=PAPER, highlightthickness=0)
        self.canvas.pack()
        root.bind("<Left>", lambda _: self.left())
        root.bind("<Right>", lambda _: self.right())
        root.bind("<Return>", lambda _: self.enter())
        root.bind("<space>", lambda _: self.enter())
        root.bind("a", lambda _: self.left())
        root.bind("d", lambda _: self.right())
        root.bind("s", lambda _: self.enter())
        self.canvas.bind("<Button-1>", self.click)

    def left(self):
        self.page = (self.page - 1) % len(PAGES)
        self.draw()

    def right(self):
        self.page = (self.page + 1) % len(PAGES)
        self.draw()

    def enter(self):
        targets = self.targets
        if targets:
            self.selected = (self.selected + 1) % len(targets)
        self.draw()

    def click(self, event):
        if event.y >= 438:
            if event.x < 265:
                self.left()
            elif event.x > 535:
                self.right()
            else:
                self.enter()

    @property
    def targets(self) -> list[dict]:
        return self.snapshot["targets"] if self.snapshot else []

    def update(self, snapshot: dict):
        selected_mmsi = self.targets[self.selected]["mmsi"] if self.targets and self.selected < len(self.targets) else None
        self.snapshot = snapshot
        self.selected = next((i for i, t in enumerate(self.targets) if t["mmsi"] == selected_mmsi), 0)
        self.draw()

    def text(self, x, y, value, size=17, bold=False, anchor="nw", fill=INK):
        self.canvas.create_text(x, y, text=value, font=("Arial", size, "bold" if bold else "normal"),
                                anchor=anchor, fill=fill)

    def line(self, *xy, width=1, fill=INK, dash=None):
        self.canvas.create_line(*xy, width=width, fill=fill, dash=dash)

    def frame(self):
        c = self.canvas
        c.delete("all")
        c.create_rectangle(0, 0, WIDTH, HEIGHT, fill=PAPER, outline=PAPER)
        self.text(18, 10, f"LOCAL {datetime.now().astimezone():%H:%M}", 30, True)
        self.text(452, 16, PAGES[self.page], 17, True)
        if self.snapshot:
            own = self.snapshot["own"]
            self.text(782, 8, "NOUS · MOY 30 MIN", 17, True, "ne")
            self.text(782, 29, f'{own["sog_avg"][1800]:.1f} kn  {own["cog_avg"][1800]:.0f}°', 21, True, "ne")
        self.line(18, 46, 782, 46, width=3)
        self.line(18, 101, 782, 101, width=3)
        self.line(18, 430, 782, 430, width=3)
        now = datetime.now().astimezone()
        self.text(22, 52, f"LOCAL {now:%H:%M:%S}  |  UTC {now.astimezone(timezone.utc):%H:%M}",
                  17, True)
        self.text(778, 54, "MÉTÉO · HEURES ESTIMÉES", 15, True, "ne")
        if self.snapshot and "weather" in self.snapshot:
            for i, item in enumerate(self.snapshot["weather"]):
                due = datetime.fromisoformat(item["estimated_utc"].replace("Z", "+00:00"))
                minutes = max(0, ceil((due - now).total_seconds() / 60))
                hours, minutes = divmod(minutes, 60)
                label = "ECMWF" if item["model"] == "ECMWF IFS" else item["model"]
                self.text(22+i*257, 78, f'{label} {item["cycle_utc"]}  {hours:02d}h{minutes:02d}',
                          18, True)
                if i < 2:
                    self.line(263+i*257, 76, 263+i*257, 97, width=2, fill="#777777")
        else:
            self.text(22, 78, "HORAIRES MÉTÉO EN ATTENTE", 17, True)
        self.text(52, 445, "◀  PAGE", 19, True)
        self.text(400, 445, "●  CIBLE", 19, True, "n")
        self.text(748, 445, "PAGE  ▶", 19, True, "ne")
        self.line(265, 438, 265, 471, width=2)
        self.line(535, 438, 535, 471, width=2)

    def draw(self):
        self.frame()
        if not self.snapshot:
            self.text(400, 225, "EN ATTENTE DES DONNÉES AIS", 25, True, "center")
            return
        if not self.targets:
            self.text(400, 225, "AUCUNE CIBLE SURVEILLÉE", 28, True, "center")
            self.text(400, 270, "Ajoutez un MMSI sous l'écran.", 20, True, "center")
            return
        (self.table_view, self.graph_view, self.detail_view)[self.page]()

    def table_view(self):
        self.text(27, 113, "REL", 17, True)
        for x, title in ((85, "DIST NM"), (207, "BATEAU"), (475, "SOG 30 MIN"), (635, "COG 30 MIN")):
            self.text(x, 113, title, 17, True)
        self.line(20, 141, 780, 141, width=2)
        start = self.selected // 6 * 6
        for i, t in enumerate(self.targets[start:start+6]):
            y = 150 + i * 40
            if start+i == self.selected:
                self.canvas.create_rectangle(20, y-4, 780, y+33, outline=INK, width=2)
            from math import cos, radians, sin
            angle = radians(t["bearing_deg"] - self.snapshot["own"]["cog"])
            dx, dy = sin(angle), -cos(angle)
            self.line(48-dx*11, y+13-dy*11, 48+dx*11, y+13+dy*11, width=4)
            self.canvas.create_polygon(48+dx*17, y+13+dy*17,
                                       48+dx*5-dy*6, y+13+dy*5+dx*6,
                                       48+dx*5+dy*6, y+13+dy*5-dx*6, fill=INK)
            self.text(85, y+2, f'{t["distance_nm"]:.2f}', 23, True)
            self.text(207, y+2, t["name"][:18], 22, True)
            self.text(475, y+2, f'{t["sog_avg"][1800]:.1f} kn', 22, True)
            self.text(635, y+2, f'{t["cog_avg"][1800]:.0f}°', 22, True)
            self.line(20, y+34, 780, y+34, fill="#888888")
        if len(self.targets) > 6:
            self.text(780, 381, f"{start+1}–{min(start+6, len(self.targets))}/{len(self.targets)}",
                      15, True, "ne")

    def graph_view(self):
        if not self.targets:
            return
        t = self.targets[self.selected]
        self.text(27, 112, t["name"], 26, True)
        self.text(770, 113, f'ÉCART {t["distance_nm"]:.2f} NM', 24, True, "ne")
        x0, y0, w, h = 78, 168, 660, 190
        self.line(x0, y0, x0, y0+h, width=3)
        self.line(x0, y0+h, x0+w, y0+h, width=3)
        points = [(time, gap) for time, gap in t["history"] if time >= self.snapshot["timestamp"] - 300]
        if points:
            values = [gap for _, gap in points]
            low, high = min(values), max(values)
            pad = max(.05, (high-low)*.15)
            low, high = low-pad, high+pad
            for fraction in (0, .5, 1):
                y = y0+h - fraction*h
                self.line(x0, y, x0+w, y, fill="#888888", dash=(4, 5))
                self.text(69, y-8, f"{low + fraction*(high-low):.2f}", 16, True, anchor="e")
            end = self.snapshot["timestamp"]
            coords = []
            for time, gap in points:
                coords.extend((x0+w*(time-(end-300))/300, y0+h-(gap-low)/(high-low)*h))
            if len(coords) >= 4:
                self.line(*coords, width=4)
            elif len(coords) == 2:
                self.canvas.create_oval(coords[0]-3, coords[1]-3, coords[0]+3, coords[1]+3, fill=INK)
        self.text(x0, 373, "-5 MIN", 17, True)
        self.text(x0+w, 373, "MAINTENANT", 17, True, anchor="ne")
        self.text(78, 402, "DISTANCE (NM) · COURBE MONTANTE = ÉCART AUGMENTE", 16, True)

    def detail_view(self):
        if not self.targets:
            return
        t = self.targets[self.selected]
        self.text(27, 109, t["name"], 30, True)
        self.text(28, 149, f'MMSI  {t["mmsi"]}', 17, True)
        left = [
            ("DISTANCE", f'{t["distance_nm"]:.2f} NM'),
            ("RELEVEMENT", f'{t["bearing_deg"]:.0f}°'),
            ("SOG / COG", f'{t["sog"]:.1f} kn  /  {t["cog"]:.0f}°'),
            ("CPA / TCPA", f'{t["cpa_nm"]:.2f} NM  /  {t["tcpa_min"]:.0f} min'),
        ]
        right = [
            ("SOG 30s / 2m / 5m", " / ".join(f'{t["sog_avg"][v]:.1f}' for v in (30, 120, 300))),
            ("COG 30s / 2m / 5m", " / ".join(f'{t["cog_avg"][v]:.0f}°' for v in (30, 120, 300))),
            ("GAIN 30s / 2m / 5m", " / ".join(f'{t["gain_m"][v]:+.0f}' for v in (30, 120, 300)) + " m"),
        ]
        self.line(390, 149, 390, 414, width=3)
        for i, (label, value) in enumerate(left):
            y = 185+i*56
            self.text(28, y, label, 17, True)
            self.text(28, y+20, value, 24, True)
        for i, (label, value) in enumerate(right):
            y = 185+i*83
            self.text(416, y, label, 17, True)
            self.text(416, y+25, value, 23, True)
