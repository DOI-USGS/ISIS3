#!/usr/bin/env python3
"""Generators for the small, programmatically made gtest inputs.

Developer tool used by build_gtest_data.py for files that are read in full
and are too large to commit, where the tests check how the code behaves
rather than mission-specific values. Each generator writes a deterministic
file; nothing here runs during the tests.

  decimate_dsk    a coarse type 2 DSK with the same body, surface, frame and
                  coverage as a source DSK, sampled by ray casting the source
                  on a regular latitude/longitude grid.
  ellipsoid_dsk   a single-segment type 2 DSK of a triaxial ellipsoid.

Usage:
  make_synthetic_data.py decimate-dsk SOURCE.bds OUT.bds [--grid N]
  make_synthetic_data.py ellipsoid-dsk OUT.bds --radii A B C [--grid N]
      [--body NAME] [--frame NAME] [--surface ID]
"""

import argparse
import math
import os
import sys

import numpy as np
import spiceypy as sp

# Spatial index sizing for small models (see the dskmi2 documentation).
FINSCL, CORSCL = 5.0, 4
WORKSZ, VOXPSZ, VOXLSZ, SPXISZ = 1000000, 100000, 200000, 2000000


def grid_plates(nlon, nlat, wrap):
    """Two triangles per grid cell, 1-based vertex indices, outward winding
    for vertices ordered lat-major with longitude increasing eastward."""
    plates = []
    cols = nlon if wrap else nlon - 1
    for j in range(nlat - 1):
        for i in range(cols):
            i1 = (i + 1) % nlon
            a, b = j * nlon + i + 1, j * nlon + i1 + 1
            c, d = (j + 1) * nlon + i + 1, (j + 1) * nlon + i1 + 1
            plates += [[a, b, d], [a, d, c]]
    return plates


def write_dsk(out, verts, plates, body, surface, dclass, frame, corsys, bounds, times):
    if os.path.exists(out):
        os.remove(out)
    verts = np.asarray(verts, dtype=float)
    plates = np.asarray(plates, dtype=np.int32)
    spaixd, spaixi = sp.dskmi2(verts, plates, FINSCL, CORSCL, WORKSZ, VOXPSZ, VOXLSZ, True, SPXISZ)
    handle = sp.dskopn(out, "gtest synthetic DSK", 0)
    sp.dskw02(handle, body, surface, dclass, frame, corsys, np.zeros(10),
              *bounds, times[0], times[1], verts, plates, spaixd, spaixi)
    sp.dskcls(handle, True)


def decimate_dsk(source, out, grid=33):
    """Coarse copy of SOURCE: same descriptor, surface sampled on a grid.

    Regional models are sampled on a grid x grid lon/lat raster; global ones
    use the closed sphere mesh of sphere_mesh (no seam or pole slivers)."""
    handle = sp.dasopr(source)
    dladsc = sp.dlabfs(handle)
    d = sp.dskgd(handle, dladsc)
    if d.corsys != 1:
        sys.exit("decimate_dsk supports latitudinal coverage only")
    far = 10.0 * d.co3max

    def surface(u):
        point, found = sp.dskx02(handle, dladsc, u * far, -u)[1:3]
        if not found:  # outside the model's footprint: fall back to the mean radius
            point = u * 0.5 * (d.co3min + d.co3max)
        return point

    is_global = (d.co1max - d.co1min > 2 * math.pi - 1e-6 and
                 d.co2max - d.co2min > math.pi - 1e-6)
    if is_global:
        dirs, plates = sphere_mesh(grid)
    else:
        dirs = []
        for lat in np.linspace(d.co2min, d.co2max, grid):
            for lon in np.linspace(d.co1min, d.co1max, grid):
                dirs.append([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])
        plates = grid_plates(grid, grid, False)
    verts = [surface(np.array(u)) for u in dirs]
    sp.dascls(handle)
    frame = sp.frmnam(d.frmcde)
    bounds = (d.co1min, d.co1max, d.co2min, d.co2max, d.co3min, d.co3max)
    write_dsk(out, verts, plates, d.center, d.surfce, d.dclass,
              frame, d.corsys, bounds, (d.start, d.stop))
    return len(verts), len(plates)


def sphere_mesh(grid):
    """Unit directions and plates of a closed mesh: `grid` latitude rows (plus
    poles) by 2*grid longitudes. Plates are 1-based, outward-facing."""
    nlon, nlat = 2 * grid, grid
    dirs = [[0.0, 0.0, -1.0]]
    for j in range(1, nlat + 1):
        lat = -math.pi / 2 + j * math.pi / (nlat + 1)
        for i in range(nlon):
            lon = 2 * math.pi * i / nlon
            dirs.append([math.cos(lat) * math.cos(lon), math.cos(lat) * math.sin(lon), math.sin(lat)])
    dirs.append([0.0, 0.0, 1.0])
    south, north = 1, len(dirs)
    plates = []
    for i in range(nlon):  # south cap
        plates.append([south, 2 + (i + 1) % nlon, 2 + i])
    for j in range(nlat - 1):
        for i in range(nlon):
            i1 = (i + 1) % nlon
            p, q = 2 + j * nlon + i, 2 + j * nlon + i1
            r, s = 2 + (j + 1) * nlon + i, 2 + (j + 1) * nlon + i1
            plates += [[p, q, s], [p, s, r]]
    top = 2 + (nlat - 1) * nlon
    for i in range(nlon):  # north cap
        plates.append([top + i, top + (i + 1) % nlon, north])
    return dirs, plates


def ellipsoid_dsk(out, radii, grid=16, body=499, frame="IAU_MARS", surface=1):
    """Closed triaxial ellipsoid on the sphere_mesh(grid) topology."""
    a, b, c = radii
    dirs, plates = sphere_mesh(grid)
    verts = [[a * x, b * y, c * z] for x, y, z in dirs]
    rmax = max(a, b, c)
    bounds = (-math.pi, math.pi, -math.pi / 2, math.pi / 2, 0.0, rmax * 1.01)
    write_dsk(out, verts, plates, body, surface, 1, frame, 1, bounds, (-1e10, 1e10))
    return len(verts), len(plates)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decimate-dsk")
    d.add_argument("source")
    d.add_argument("out")
    d.add_argument("--grid", type=int, default=33)
    e = sub.add_parser("ellipsoid-dsk")
    e.add_argument("out")
    e.add_argument("--radii", type=float, nargs=3, required=True)
    e.add_argument("--grid", type=int, default=16)
    e.add_argument("--body", default="499")
    e.add_argument("--frame", default="IAU_MARS")
    e.add_argument("--surface", type=int, default=1)
    args = ap.parse_args()
    if args.cmd == "decimate-dsk":
        decimate_dsk(args.source, args.out, args.grid)
    else:
        body = int(args.body) if args.body.lstrip("-").isdigit() else sp.bodn2c(args.body)
        nv, np_ = ellipsoid_dsk(args.out, args.radii, args.grid, body, args.frame, args.surface)
        print(f"{args.out}: {nv} vertices, {np_} plates")


if __name__ == "__main__":
    main()
