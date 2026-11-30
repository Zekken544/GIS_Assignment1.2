"""Search Sentinel-2 L2A scenes and request small, co-registered GeoTIFFs."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from math import floor
from urllib.parse import urljoin, urlsplit

import numpy as np
from pyproj import Transformer
from rasterio.io import MemoryFile
import requests

CATALOG = "https://stac.dataspace.copernicus.eu/v1/search"
TOKEN = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"
PROCESS = "https://sh.dataspace.copernicus.eu/process/v1"
RESOLUTION = 10
SIZE = 120
HALF = SIZE * RESOLUTION / 2
EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: ["B04", "B03", "B02", "B08", "SCL", "dataMask"],
    output: { bands: 6, sampleType: "FLOAT32" }
  };
}
function evaluatePixel(s) {
  return [s.B04, s.B03, s.B02, s.B08, s.SCL, s.dataMask];
}
"""


@dataclass(frozen=True)
class Area:
    latitude: float
    longitude: float
    epsg: int
    east: float
    north: float

    @classmethod
    def from_pin(cls, latitude, longitude):
        if not -80 <= latitude <= 84 or not -180 <= longitude <= 180:
            raise ValueError("Enter latitude from -80 to 84 and longitude from -180 to 180.")
        zone = min(60, floor((longitude + 180) / 6) + 1)
        epsg = (32600 if latitude >= 0 else 32700) + zone
        east, north = Transformer.from_crs(4326, epsg, always_xy=True).transform(longitude, latitude)
        return cls(latitude, longitude, epsg, east, north)

    @property
    def bounds(self):
        return self.east - HALF, self.north - HALF, self.east + HALF, self.north + HALF

    @property
    def geographic_bounds(self):
        return Transformer.from_crs(self.epsg, 4326, always_xy=True).transform_bounds(*self.bounds)


def catalog_days(session, area, start, end):
    """Return unique acquisition dates with the lowest tile cloud score for each."""
    params = {
        "collections": "sentinel-2-l2a",
        "bbox": ",".join(f"{value:.7f}" for value in area.geographic_bounds),
        "datetime": f"{start}T00:00:00Z/{end}T23:59:59Z",
        "limit": 100,
    }
    days = {}
    url = CATALOG
    visited = set()
    while url:
        response = session.get(url, params=params, timeout=25)
        response.raise_for_status()
        if response.url in visited:
            raise ValueError("Copernicus catalogue repeated a result page.")
        visited.add(response.url)
        payload = response.json()
        for feature in payload["features"]:
            props = feature["properties"]
            day = date.fromisoformat(props["datetime"][:10])
            cloud = props.get("eo:cloud_cover")
            score = float(cloud) if cloud is not None else 100.0
            days[day] = min(days.get(day, 101.0), score)
        next_link = next((link["href"] for link in payload.get("links", [])
                          if link["rel"] == "next"), None)
        url = urljoin(response.url, next_link) if next_link else None
        if url and urlsplit(url).netloc != urlsplit(CATALOG).netloc:
            raise ValueError("Unexpected Copernicus catalogue pagination address.")
        params = None
    return days


def candidate_days(session, area, today=None):
    today = today or datetime.now(timezone.utc).date()
    # Use corresponding seasons in both hemispheres.
    months = (7, 8, 9) if area.latitude >= 0 else (1, 2, 3)
    selected = set()
    for year in sorted({2021, *range(today.year - 5, today.year + 1)}):
        start = date(year, months[0], 1)
        if start > today:
            continue
        end = min(today, date(year, months[-1] + 1, 1) - timedelta(days=1))
        days = catalog_days(session, area, start, end)
        # Sample low-cloud acquisitions from separate time windows.
        window = 10 if year == 2021 else 22
        best = {}
        for day, cloud in days.items():
            slot = (day - start).days // window
            if slot not in best or (cloud, day) < best[slot]:
                best[slot] = cloud, day
        selected.update(day for _, day in best.values())
    recent = catalog_days(session, area, today - timedelta(days=45), today)
    selected.update(sorted(recent, reverse=True)[:8])
    return sorted(selected), months


class Copernicus:
    def __init__(self, session, client_id, client_secret):
        self.session = session
        self.credentials = {
            "grant_type": "client_credentials",
            "client_id": client_id,
            "client_secret": client_secret,
        }
        self.token = None

    def authenticate(self):
        response = self.session.post(TOKEN, data=self.credentials, timeout=20)
        if response.status_code in (400, 401):
            raise ValueError("Copernicus rejected the OAuth credentials. Check your local .env file.")
        response.raise_for_status()
        self.token = response.json()["access_token"]

    def image(self, area, day):
        if self.token is None:
            self.authenticate()
        payload = {
            "input": {
                "bounds": {
                    "bbox": list(area.bounds),
                    "properties": {"crs": f"http://www.opengis.net/def/crs/EPSG/0/{area.epsg}"},
                },
                "data": [{
                    "type": "sentinel-2-l2a",
                    "dataFilter": {
                        "timeRange": {"from": f"{day}T00:00:00Z", "to": f"{day}T23:59:59Z"},
                        "mosaickingOrder": "leastCC",
                    },
                    "processing": {"upsampling": "NEAREST", "downsampling": "NEAREST"},
                }],
            },
            "output": {
                "width": SIZE, "height": SIZE,
                "responses": [{"identifier": "default", "format": {"type": "image/tiff"}}],
            },
            "evalscript": EVALSCRIPT,
        }
        for _ in range(2):
            response = self.session.post(
                PROCESS, json=payload, headers={"Authorization": f"Bearer {self.token}"},
                timeout=35,
            )
            if response.status_code != 401:
                break
            self.authenticate()
        if response.status_code == 429:
            raise ValueError("Copernicus request limit reached. Try again later.")
        response.raise_for_status()
        with MemoryFile(response.content) as raster:
            with raster.open() as image:
                bands = image.read()
        if bands.shape != (6, SIZE, SIZE):
            raise ValueError("Unexpected image dimensions returned by Copernicus.")
        return np.asarray(bands, dtype=np.float32)
