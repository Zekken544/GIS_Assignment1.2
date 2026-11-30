"""Local desktop interface for the coordinate-based river width analyzer."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import math
import os
from pathlib import Path
import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from dotenv import load_dotenv
import numpy as np
from PIL import Image, ImageDraw, ImageTk
import requests

from copernicus import Area, Copernicus, candidate_days
from public_sentinel import PublicSentinel
from river import Scene, locate_transect, measure, summarize

ROOT = Path(__file__).resolve().parent
DEMO_PIN = "49.64254167, 100.12999722"
MAP_SIZE = 300


DMS_ANGLE = r"""(\d{1,3})\s*°\s*(\d{1,2})\s*['′’]\s*(\d{1,2}(?:\.\d+)?)\s*["″”]\s*"""
DMS_PAIR = re.compile(DMS_ANGLE + r"([NS])\s*,?\s*" + DMS_ANGLE + r"([EW])", re.IGNORECASE)


def decimal_degrees(degrees, minutes, seconds, direction):
    minutes, seconds = int(minutes), float(seconds)
    if minutes >= 60 or seconds >= 60:
        raise ValueError("Minutes and seconds must each be less than 60.")
    value = int(degrees) + minutes / 60 + seconds / 3600
    return -value if direction.upper() in ("S", "W") else value


def read_pin(value):
    match = DMS_PAIR.fullmatch(value.strip())
    if match:
        parts = match.groups()
        latitude = decimal_degrees(*parts[:4])
        longitude = decimal_degrees(*parts[4:])
    else:
        try:
            latitude, longitude = (float(part.strip()) for part in value.split(","))
        except ValueError:
            raise ValueError("Enter decimal latitude, longitude or paste a Google Earth coordinate.") from None
    if not (math.isfinite(latitude) and math.isfinite(longitude)):
        raise ValueError("Coordinates must be finite numbers.")
    return Area.from_pin(latitude, longitude)


def painted_map(result, line):
    scene = result.scene
    pixels = scene.rgb.copy()
    pixels[scene.water] = (0.35 * pixels[scene.water] + 0.65 * np.array([22, 148, 229])).astype(np.uint8)
    pixels[~scene.valid] = (0.45 * pixels[~scene.valid] + 0.55 * np.array([132, 130, 129])).astype(np.uint8)
    image = Image.fromarray(pixels).resize((MAP_SIZE, MAP_SIZE), Image.Resampling.NEAREST)
    overlay = ImageDraw.Draw(image)
    scale = MAP_SIZE / pixels.shape[0]

    def canvas_point(xy):
        return tuple(np.clip((xy + 0.5) * scale, 0, MAP_SIZE - 1))

    _, xy, _, _ = line.samples()
    overlay.line([canvas_point(xy[0]), canvas_point(xy[-1])], fill="#ffffff", width=2)
    overlay.line([canvas_point(result.start), canvas_point(result.end)], fill="#ffda57", width=4)
    x, y = canvas_point(line.center)
    overlay.ellipse((x - 3, y - 3, x + 3, y + 3), fill="#ffda57", outline="#172639")
    return ImageTk.PhotoImage(image)


class RiverApp:
    def __init__(self, root):
        self.root = root
        self.messages = queue.Queue()
        self.results = []
        self.maps = []
        self.pin = tk.StringVar(value=DEMO_PIN)
        self.status = tk.StringVar(value="Paste decimal degrees or a Google Earth coordinate near a river.")
        root.title("River Width Explorer")
        root.minsize(1010, 710)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(3, weight=1)

        controls = ttk.Frame(root, padding=(16, 14, 16, 4))
        controls.grid(row=0, sticky="ew")
        ttk.Label(controls, text="River Width Explorer", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        form = ttk.Frame(controls)
        form.pack(fill="x", pady=(9, 0))
        ttk.Label(form, text="Latitude, longitude").pack(side="left")
        entry = ttk.Entry(form, textvariable=self.pin, width=44)
        entry.pack(side="left", padx=8)
        entry.bind("<Return>", lambda _: self.run())
        self.button = ttk.Button(form, text="Analyze", command=self.run)
        self.button.pack(side="left")
        self.export_button = ttk.Button(form, text="Export CSV", command=self.export, state="disabled")
        self.export_button.pack(side="right")
        ttk.Label(root, textvariable=self.status, padding=(16, 6)).grid(row=1, sticky="ew")

        maps = ttk.Frame(root, padding=12)
        maps.grid(row=2, sticky="ew")
        self.cards = []
        for index in range(3):
            maps.columnconfigure(index, weight=1)
            card = ttk.Frame(maps)
            card.grid(row=0, column=index, padx=6, sticky="n")
            title = ttk.Label(card, font=("Segoe UI", 11, "bold"))
            title.pack()
            image = ttk.Label(card)
            image.pack(pady=4)
            self.cards.append((title, image))

        summary = ttk.Frame(root, padding=(16, 4, 16, 12))
        summary.grid(row=3, sticky="nsew")
        summary.columnconfigure(0, weight=1)
        summary.rowconfigure(1, weight=1)
        ttk.Label(summary, text="Blue: classified water    Yellow: measured width    Gray: uncertain or missing pixels",
                  wraplength=960).grid(row=0, sticky="w", pady=(0, 6))
        self.table = ttk.Treeview(summary, columns=("date", "width", "comparison"), show="headings", height=7)
        for key, heading, width in [("date", "Image date (UTC)", 140),
                                    ("width", "Estimated width (m)", 180),
                                    ("comparison", "Included in seasonal comparison", 240)]:
            self.table.heading(key, text=heading)
            self.table.column(key, width=width, anchor="center")
        self.table.grid(row=1, sticky="nsew")
        scrollbar = ttk.Scrollbar(summary, orient="vertical", command=self.table.yview)
        scrollbar.grid(row=1, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scrollbar.set)
        root.after(120, self.poll)

    def run(self):
        if self.button.instate(["disabled"]):
            return
        try:
            area = read_pin(self.pin.get())
            load_dotenv(ROOT / ".env")
            key = os.getenv("CDSE_CLIENT_ID", "").strip()
            secret = os.getenv("CDSE_CLIENT_SECRET", "").strip()
            if bool(key) != bool(secret):
                raise ValueError("Set both Copernicus credentials in .env or leave both fields blank.")
        except ValueError as error:
            self.status.set(str(error))
            return
        self.button.state(["disabled"])
        self.export_button.state(["disabled"])
        self.results.clear()
        for item in self.table.get_children():
            self.table.delete(item)
        for title, image in self.cards:
            title.configure(text="")
            image.configure(image="")
        self.maps.clear()
        self.status.set("Searching the Copernicus archive…")
        threading.Thread(target=self.analyze, args=(area, key, secret), daemon=True).start()

    def analyze(self, area, key, secret):
        try:
            with requests.Session() as session:
                days, months = candidate_days(session, area)
                if key:
                    archive = Copernicus(session, key, secret)
                    scenes = []
                    for index, day in enumerate(days, 1):
                        self.progress(day, index, len(days))
                        scenes.append(Scene.from_bands(day, archive.image(area, day)))
                else:
                    scenes = self.public_scenes(area, days)
            scenes = sorted((scene for scene in scenes if scene.valid.any()), key=lambda scene: scene.day)
            seasonal = [scene for scene in scenes if scene.day.month in months]
            line = locate_transect(seasonal)
            results = [result for scene in scenes if (result := measure(scene, line)) is not None]
            summary = summarize(results, months)
            self.messages.put(("result", (area, results, line, summary, months, len(days))))
        except requests.RequestException as error:
            response = error.response
            detail = f"HTTP {response.status_code}" if response is not None else type(error).__name__
            self.messages.put(("error", f"Could not retrieve satellite imagery ({detail})."))
        except (ValueError, OSError, KeyError) as error:
            self.messages.put(("error", str(error)))

    def progress(self, day, index, total):
        self.messages.put(("status", f"Analyzing satellite imagery ({index} of {total}) • {day}"))

    def public_scenes(self, area, days):
        def load(day):
            with requests.Session() as session:
                return Scene.from_bands(day, PublicSentinel(session).image(area, day))

        scenes = []
        with ThreadPoolExecutor(max_workers=6) as pool:
            pending = [pool.submit(load, day) for day in days]
            for index, task in enumerate(as_completed(pending), 1):
                scene = task.result()
                scenes.append(scene)
                self.progress(scene.day, index, len(days))
        return scenes

    def poll(self):
        while True:
            try:
                kind, payload = self.messages.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.status.set(payload)
            elif kind == "error":
                self.status.set(payload)
                self.button.state(["!disabled"])
            else:
                self.show_results(*payload)
        self.root.after(120, self.poll)

    def show_results(self, area, results, line, summary, months, candidate_count):
        median, typical, widest, latest = summary
        self.results = results
        self.area = area
        self.months = months
        seasonal_count = sum(result.scene.day.month in months for result in results)
        self.status.set(f"Widest observed is {widest.meters - median:.0f} m above the seasonal median "
                        f"• {seasonal_count} seasonal widths • {len(results)} usable of {candidate_count} sampled dates")
        cards = [
            (f"Typical {median:.0f} m • image {typical.meters:.0f} m ({typical.scene.day})", typical),
            (f"Widest observed {widest.meters:.0f} m • {widest.scene.day}", widest),
            (f"Latest clear {latest.meters:.0f} m • {latest.scene.day}", latest),
        ]
        for (title, image), (heading, result) in zip(self.cards, cards):
            photo = painted_map(result, line)
            self.maps.append(photo)
            title.configure(text=heading)
            image.configure(image=photo)
        for result in sorted(results, key=lambda item: item.scene.day, reverse=True):
            self.table.insert("", "end", values=(result.scene.day, f"{result.meters:.0f}",
                                                "Yes" if result.scene.day.month in months else "No"))
        self.button.state(["!disabled"])
        self.export_button.state(["!disabled"])

    def export(self):
        filename = filedialog.asksaveasfilename(initialdir=ROOT, defaultextension=".csv",
                                               initialfile="river_widths.csv", filetypes=[("CSV", "*.csv")])
        if not filename:
            return
        try:
            with open(filename, "w", encoding="utf-8-sig", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(["latitude", "longitude", "image_date_utc", "estimated_width_m", "seasonal_comparison"])
                for result in self.results:
                    day = result.scene.day
                    writer.writerow([self.area.latitude, self.area.longitude, day, f"{result.meters:.0f}",
                                     day.month in self.months])
        except OSError as error:
            self.status.set(f"Could not save CSV: {error}")
        else:
            self.status.set(f"Saved {len(self.results)} widths to {Path(filename).name}.")


if __name__ == "__main__":
    window = tk.Tk()
    RiverApp(window)
    window.mainloop()
