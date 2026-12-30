#!/usr/bin/env python3
"""Write a sparse, full-size copy of an ISIS cube.

Developer tool for building the committed gtest data tree. Tests that use a
global DEM (2 GB for $base/dems/ldem_128ppd_..., for example) read only a few
of its tiles, and different tests read different parts of the globe; other
tests open large cubes only for their camera model. This tool keeps the
cube's full dimensions, label and tables, but stores only the requested
tiles, copied value for value. All other tiles are left unwritten (GDAL
SPARSE_OK), so they cost no space and read back as nodata (ISIS Null).

The output OUT.cub is an ordinary ISIS label with the source's tables and
other blobs attached (History is dropped), whose Core points at the pixel
data in OUT.cub.tif:

    Object = Core
      ^Core  = OUT.cub.tif
      Format = GTiff

so code that reads the label with Pvl directly keeps working, and Cube opens
the pixels through GDAL (GdalIoHandler). The output keeps the source file
name, so labels that reference the cube need no changes.

The tiles to keep come from a read audit (see isis/tests/data/gtestData/
README.md): a TSV whose columns 2-8 are file, sample, line, samples, lines,
band and band count of every Cube::read of the source (the band count is
optional). Tile and BandSequential cubes are supported.

Usage:
  make_sparse_cube.py SOURCE.cub OUT.cub --reads reads.tsv [--margin TILES]
  make_sparse_cube.py SOURCE.cub OUT.cub --window S0 S1 L0 L1 [...]
"""

import argparse
import os
import re
import sys

import numpy as np
from osgeo import gdal

gdal.UseExceptions()

ISIS_TYPES = {"UnsignedByte": (np.uint8, gdal.GDT_Byte, 0),
              "SignedWord": (np.int16, gdal.GDT_Int16, -32768),
              "UnsignedWord": (np.uint16, gdal.GDT_UInt16, 0),
              # ISIS Null for Real pixels (bit pattern 0xFF7FFFFB)
              "Real": (np.float32, gdal.GDT_Float32,
                       float(np.frombuffer(b"\xfb\xff\x7f\xff", "<f4")[0]))}

LABEL_BYTES = 65536


def read_label(path):
    with open(path, "rb") as f:
        head = f.read(65536).decode("latin1")
        m = re.search(r"Object = Label\s+Bytes\s*=\s*(\d+)", head)
        f.seek(0)
        label = f.read(int(m.group(1)) if m else 65536).decode("latin1").split("\0")[0]
    end = re.search(r"^End\s*$", label, re.M)
    return label[:end.start()] if end else label


def kw(text, name):
    m = re.search(r"^\s*" + name + r"\s*=\s*([^\s<]+)", text, re.M)
    if not m:
        raise ValueError(f"{name} not in label")
    return m.group(1)


def top_objects(label):
    """(start, end, text) of each top-level Object block."""
    out, depth, start = [], 0, None
    for m in re.finditer(r"^([ \t]*)(Object|End_Object)\b.*$\n?", label, re.M):
        if m.group(2) == "Object":
            if depth == 0:
                start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0:
                out.append((start, m.end(), label[start:m.end()]))
    return out


def set_kw(block, name, value):
    new, n = re.subn(r"^(\s*" + re.escape(name) + r"\s*=\s*)[^\n<]*?(\s*<[^>]*>)?$",
                     lambda m: m.group(1) + value + (m.group(2) or ""), block, count=1, flags=re.M)
    if n != 1:
        raise ValueError(f"cannot set {name}")
    return new


def build(source, out, reads=(), window=(), margin=0, match=None, all_bands=False, block=None):
    """Write OUT (+ OUT.tif) as a sparse copy of SOURCE; returns (kept, total) tiles.

    BLOCK (a multiple of 16 dividing the source tile size) keeps finer
    sub-blocks of each source tile: less data for scattered small reads, at the
    cost of a larger (all-zero, highly compressible) GeoTIFF tile index."""
    label = read_label(source)
    ns, nl, nb = (int(kw(label, k)) for k in ("Samples", "Lines", "Bands"))
    fmt = kw(label, "Format")
    if fmt == "Tile":
        ts, tl = int(kw(label, "TileSamples")), int(kw(label, "TileLines"))
    elif fmt == "BandSequential":
        ts, tl = ns, 1  # each line of each band acts as one full-width tile
    else:
        raise ValueError(f"Unsupported cube format {fmt}")
    dtype, gtype, nodata = ISIS_TYPES[kw(label, "Type")]
    if kw(label, "ByteOrder") != "Lsb":
        raise ValueError("Only Lsb cubes are supported")
    base, mult = float(kw(label, "Base")), float(kw(label, "Multiplier"))
    objects = top_objects(label)
    core_obj = next(o for o in objects if re.match(r"\s*Object = IsisCube", o[2]))
    start = int(kw(core_obj[2], "StartByte")) - 1
    if block and fmt == "Tile" and ts % block == 0 and tl % block == 0 and block % 16 == 0:
        ts_out, tl_out = block, block
    else:
        ts_out, tl_out = ts, tl
    ntc, ntr = -(-ns // ts), -(-nl // tl)
    ntc_out, ntr_out = -(-ns // ts_out), -(-nl // tl_out)

    windows = [tuple(w) + (None,) for w in window]  # None: every band
    name = os.path.basename(match or source)
    for path in reads:
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) >= 7 and os.path.basename(p[1]) == name:
                s, l, ss, ll, b = (int(v) for v in p[2:7])
                nbands = int(p[7]) if len(p) >= 8 else 1
                for bb in ([None] if all_bands else range(b, b + nbands)):
                    windows.append((s, s + ss - 1, l, l + ll - 1, bb))
    tiles = set()
    for s0, s1, l0, l1, band in windows:
        s0, s1, l0, l1 = max(1, s0), min(ns, s1), max(1, l0), min(nl, l1)
        if s0 > s1 or l0 > l1:
            continue
        # kept blocks, in output-block units (margin counts output blocks)
        for c in range(max(0, (s0 - 1) // ts_out - margin), min(ntc_out - 1, (s1 - 1) // ts_out + margin) + 1):
            for r in range(max(0, (l0 - 1) // tl_out - margin), min(ntr_out - 1, (l1 - 1) // tl_out + margin) + 1):
                for b in (range(nb) if band is None else [band - 1]):
                    if 0 <= b < nb:
                        tiles.add((b, c, r))
    # No tiles is fine: label and tables only, for cubes opened just for their
    # camera model.

    # Pixels: plain sparse GeoTIFF; GeoTIFF blocks must be multiples of 16.
    tif = out + ".tif"
    bx = ts_out if ts_out % 16 == 0 and ts_out <= 4096 else 256
    by = tl_out if tl_out % 16 == 0 and tl_out <= 4096 else 256
    gdal.SetCacheMax(512 * 1024 * 1024)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    for stale in (tif, tif + ".partial", out):
        if os.path.exists(stale):
            os.remove(stale)
    ds = gdal.GetDriverByName("GTiff").Create(
        tif + ".partial", ns, nl, nb, gtype,
        ["TILED=YES", f"BLOCKXSIZE={bx}", f"BLOCKYSIZE={by}", "COMPRESS=DEFLATE",
         "PREDICTOR=3" if dtype == np.float32 else "PREDICTOR=2", "ZLEVEL=9",
         "SPARSE_OK=TRUE", "INTERLEAVE=BAND"])
    for b in range(nb):
        band = ds.GetRasterBand(b + 1)
        band.SetOffset(base)
        band.SetScale(mult)
        if nodata is not None:
            band.SetNoDataValue(nodata)
    tile_bytes = ts * tl * np.dtype(dtype).itemsize
    # group kept output blocks by the source tile that holds them
    by_source = {}
    for b, c, r in tiles:
        x0, y0 = c * ts_out, r * tl_out
        by_source.setdefault((b, x0 // ts, y0 // tl), []).append((x0, y0))
    with open(source, "rb") as f:
        for (b, sc, sr), blocks in sorted(by_source.items()):
            f.seek(start + ((b * ntr + sr) * ntc + sc) * tile_bytes)
            tile = np.frombuffer(f.read(tile_bytes), dtype="<" + np.dtype(dtype).str[1:]).reshape(tl, ts)
            for x0, y0 in sorted(blocks):
                w, h = min(ts_out, ns - x0), min(tl_out, nl - y0)
                ox, oy = x0 - sc * ts, y0 - sr * tl
                ds.GetRasterBand(b + 1).WriteArray(tile[oy:oy + h, ox:ox + w], x0, y0)
    ds = None
    os.replace(tif + ".partial", tif)

    # Label: the source label with Core pointing at the GeoTIFF and every blob
    # except History carried along, attached after the label area.
    core = core_obj[2]
    core = re.sub(r"^(\s*)StartByte(\s*)=\s*\d+\s*$", lambda m: f"{m.group(1)}^Core{m.group(2)}= "
                  f"{os.path.basename(tif)}", core, count=1, flags=re.M)
    core = set_kw(core, "Format", "GTiff")
    core = re.sub(r"^\s*Tile(Samples|Lines)\s*=.*\n", "", core, flags=re.M)
    blobs = []
    with open(source, "rb") as f:
        for s0, e0, text in objects:
            if text is core_obj[2] or re.match(r"\s*Object = (Label|History)\b", text):
                continue
            if not re.search(r"^\s*StartByte\s*=", text, re.M):
                blobs.append((text, None))  # plain label object (e.g. NaifKeywords)
                continue
            f.seek(int(kw(text, "StartByte")) - 1)
            blobs.append((text, f.read(int(kw(text, "Bytes")))))
    offset = LABEL_BYTES + 1
    blob_text, blob_data = "", bytearray()
    for text, data in blobs:
        if data is None:
            blob_text += text + "\n"
            continue
        blob_text += set_kw(text, "StartByte", str(offset + len(blob_data))) + "\n"
        blob_data += data
    new_label = (core + f"\nObject = Label\n  Bytes = {LABEL_BYTES}\nEnd_Object\n\n" +
                 blob_text + "End\n")
    if len(new_label) > LABEL_BYTES:
        raise ValueError("label does not fit in the label area")
    with open(out, "wb") as o:
        o.write(new_label.encode("latin1").ljust(LABEL_BYTES, b"\0"))
        o.write(blob_data)
    size = os.path.getsize(out) + os.path.getsize(tif)
    print(f"{out}: {ns}x{nl}x{nb}, kept {len(tiles)} of {ntc_out * ntr_out * nb} tiles, {size} bytes")
    return len(tiles), ntc_out * ntr_out * nb


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("out")
    ap.add_argument("--reads", nargs="+", default=[], help="read-audit TSVs (other files' rows are ignored)")
    ap.add_argument("--match", help="match audit rows by this file name instead of SOURCE's")
    ap.add_argument("--window", nargs=4, type=int, action="append", default=[],
                    metavar=("S0", "S1", "L0", "L1"), help="1-based inclusive pixel window to keep")
    ap.add_argument("--margin", type=int, default=0, help="extra tiles to keep around each read")
    ap.add_argument("--all-bands", action="store_true",
                    help="keep every band of each tile read (for audits without band counts)")
    args = ap.parse_args()
    build(args.source, args.out, args.reads, args.window, args.margin, args.match, args.all_bands)


if __name__ == "__main__":
    main()
