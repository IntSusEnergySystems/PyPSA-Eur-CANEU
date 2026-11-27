# SPDX-License-Identifier: MIT
"""
Rasters for the ground-PV exclusions of ``determine_availability_matrix`` (``solar``,
``solar-hsat``, when ``patex.enable``; ``scripts/_ground_pv.py``):

- ``wdpa``: designated, non-marine WDPA protected areas (``data/ground_pv/
  wdpa_designated.gpkg``, ``scripts/prepare_ground_pv_wdpa.py``) on a 100 m grid in
  EPSG:3035 over the countries of the run, 1 = protected (cell centre in a polygon,
  as atlite's own geometry rule);
- ``slope``: slope [degrees] of GEBCO's land elevation (sea at 0 m), on GEBCO's grid
  (30″, EPSG:4326).

A raster rather than atlite's geometry exclusion: the WDPA polygons of EU28 (~10⁵)
would be rasterised again for every region.
"""

import logging
import math

import geopandas as gpd
import numpy as np
import rasterio
import rasterio.features
from rasterio.transform import from_origin
from rasterio.windows import Window
from shapely.geometry import box

from scripts._ground_pv import filter_wdpa, slope_degrees
from scripts._helpers import configure_logging, set_scenario_config

logger = logging.getLogger(__name__)

RES = 100.0  # m
BLOCK = 8192  # cells per block side (rasterised one block at a time)


def write_wdpa_raster(wdpa: gpd.GeoSeries, shapes: gpd.GeoSeries, path: str) -> float:
    """Rasterise ``wdpa`` (EPSG:3035) over the bounds of ``shapes``; return the
    protected area over the countries' area (log only; polygons crossing a border
    count whole)."""
    minx, miny, maxx, maxy = shapes.total_bounds
    minx, miny = math.floor(minx / RES) * RES, math.floor(miny / RES) * RES
    maxx, maxy = math.ceil(maxx / RES) * RES, math.ceil(maxy / RES) * RES
    width, height = int((maxx - minx) / RES), int((maxy - miny) / RES)
    transform = from_origin(minx, maxy, RES, RES)
    profile = dict(
        driver="GTiff", width=width, height=height, count=1, dtype="uint8",
        crs="EPSG:3035", transform=transform, tiled=True, blockxsize=512,
        blockysize=512, compress="deflate",
    )
    index = wdpa.sindex
    protected = 0
    with rasterio.open(path, "w", **profile) as out:
        for row in range(0, height, BLOCK):
            for col in range(0, width, BLOCK):
                win = Window(col, row, min(BLOCK, width - col), min(BLOCK, height - row))
                wt = out.window_transform(win)
                bounds = rasterio.windows.bounds(win, transform)
                hits = index.query(box(*bounds))
                shape = (int(win.height), int(win.width))
                if len(hits):
                    block = rasterio.features.rasterize(
                        ((g, 1) for g in wdpa.iloc[hits]), out_shape=shape,
                        transform=wt, all_touched=False, dtype="uint8",
                    )
                    protected += int(block.sum())
                else:
                    block = np.zeros(shape, dtype="uint8")
                out.write(block, 1, window=win)
    return protected * RES**2 / shapes.area.sum()


def write_slope_raster(gebco: str, path: str) -> None:
    with rasterio.open(gebco) as dem:
        transform = dem.transform
        deg = slope_degrees(dem.read(1), transform)
    with rasterio.open(
        path, "w", driver="GTiff", height=deg.shape[0], width=deg.shape[1], count=1,
        dtype="float32", crs="EPSG:4326", transform=transform, compress="deflate",
    ) as out:
        out.write(deg, 1)


if __name__ == "__main__":
    if "snakemake" not in globals():
        from scripts._helpers import mock_snakemake

        snakemake = mock_snakemake("build_ground_pv_masks")
    configure_logging(snakemake)
    set_scenario_config(snakemake)

    shapes = gpd.read_file(snakemake.input.country_shapes).to_crs(3035).geometry
    bbox = gpd.GeoSeries([box(*shapes.total_bounds)], crs=3035)  # any file CRS
    wdpa = gpd.read_file(snakemake.input.wdpa, bbox=bbox)
    wdpa = filter_wdpa(wdpa).to_crs(3035).geometry
    wdpa = wdpa[wdpa.intersects(shapes.union_all())].reset_index(drop=True)
    logger.info(f"ground PV: {len(wdpa)} WDPA polygons in the countries of the run")
    share = write_wdpa_raster(wdpa, shapes, snakemake.output.wdpa)
    logger.info(f"ground PV: WDPA raster written, {share:.1%} of the countries' area")
    write_slope_raster(snakemake.input.gebco, snakemake.output.slope)
