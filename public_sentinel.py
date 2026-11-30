"""Read public copies of Copernicus Sentinel-2 products as small raster windows."""
from urllib.parse import urlsplit

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT

from copernicus import SIZE

CATALOG = "https://earth-search.aws.element84.com/v1/search"
BANDS = ("red", "green", "blue", "nir", "scl")


class PublicSentinel:
    def __init__(self, session):
        self.session = session

    def image(self, area, day):
        response = self.session.get(CATALOG, params={
            "collections": "sentinel-2-l2a",
            "bbox": ",".join(str(value) for value in area.geographic_bounds),
            "datetime": f"{day}T00:00:00Z/{day}T23:59:59Z",
            "limit": 50,
        }, timeout=25)
        response.raise_for_status()
        features = response.json()["features"]
        features.sort(key=lambda item: (
            item["properties"].get("eo:cloud_cover") or 0, item["id"]
        ))
        grid = np.full((6, SIZE, SIZE), np.nan, dtype=np.float32)
        grid[5] = 0
        for feature in features:
            assets = feature["assets"]
            if not all(name in assets for name in BANDS):
                continue
            offset_applied = feature["properties"].get("earthsearch:boa_offset_applied") is True
            sample = self.tile(area, assets, offset_applied)
            new = (sample[5] == 1) & (grid[5] == 0)
            grid[:, new] = sample[:, new]
            if np.all(grid[5]):
                break
        return grid

    @staticmethod
    def tile(area, assets, offset_applied):
        transform = from_bounds(*area.bounds, SIZE, SIZE)
        sample = np.zeros((6, SIZE, SIZE), dtype=np.float32)
        covered = np.ones((SIZE, SIZE), dtype=bool)
        with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                          GDAL_HTTP_TIMEOUT="20", GDAL_HTTP_MAX_RETRY="1"):
            for index, name in enumerate(BANDS):
                href = assets[name]["href"]
                address = urlsplit(href)
                if address.scheme != "https" or address.netloc != "sentinel-cogs.s3.us-west-2.amazonaws.com":
                    raise ValueError("Unexpected public Sentinel-2 image host.")
                with rasterio.open(href) as dataset:
                    with WarpedVRT(dataset, crs=f"EPSG:{area.epsg}", transform=transform,
                                   width=SIZE, height=SIZE, src_nodata=0, nodata=0,
                                   resampling=Resampling.nearest) as view:
                        raw = view.read(1)
                covered &= raw != 0
                spec = assets[name].get("raster:bands", [{}])[0]
                if name == "scl":
                    sample[index] = raw
                else:
                    offset = 0 if offset_applied else spec.get("offset", 0)
                    sample[index] = np.maximum(
                        0, raw * spec.get("scale", 0.0001) + offset
                    )
        sample[5] = covered
        return sample
