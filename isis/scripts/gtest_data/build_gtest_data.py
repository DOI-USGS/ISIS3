#!/usr/bin/env python3
"""Build the gtest data tree (isis/tests/data/gtestData) from ISIS data areas.

Developer tool. The gtests read their ISISDATA/ISISTESTDATA files from the
committed tree in isis/tests/data/gtestData, so they run without the full data
areas. This script regenerates that tree from audits of a gtest run against
the full data (see isis/tests/data/gtestData/README.md for how to make them):

  audit.tsv    every $area path the tests expanded (FileName audit)
  reads.tsv    every Cube::read of a data-area cube (pixel windows)
  kernels.tsv  every kernel load and SPICE cache window
  opens.tsv    (optional) every file the test process opened, from an
               open()/fopen() interposer; catches readers that bypass FileName

Each referenced file is reproduced in the cheapest way that keeps the tests'
results unchanged:

  copy          files up to --max-copy bytes, copied as-is
  ck/spk/pck/sclk  loaded kernels larger than --max-copy, cut to the queried
                time windows (subset_kernels.py; values inside the windows
                are unchanged)
  db            kernel databases larger than --max-copy, keeping only the
                selections that overlap the test windows
  ck-stub       CKs that are only scanned: each segment cut to its two end
                records
  trim          large text tables cut to the lines the tests look up
  synthetic     generated stand-ins (make_synthetic_data.py, SYNTHETIC below)
  unused-kernel binary kernels that were only path-expanded, never loaded
  scan-only     large kernels opened without any SPICE query window (coverage
                scans); left out
  sparse        larger cubes, full size but only the tiles the tests read
                (make_sparse_cube.py; GeoTIFF cube, read values unchanged)
  unused-large  larger files that were only path-expanded, never opened
                (for example kernel-database scans); left out
  needs-synthetic  larger files that are read in full; reported so the test
                can be changed to use generated data instead

The result is described in MANIFEST.tsv (path, bytes, method, source); files
that still need a synthetic replacement are listed in <audit-dir>/unresolved.tsv.

Usage:
  build_gtest_data.py --audit-dir DIR --isisdata /data/isis_data \
      --isistestdata /data/isis_testData --dest isis/tests/data/gtestData
"""

import argparse
import collections
import csv
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_sparse_cube  # noqa: E402
import make_synthetic_data  # noqa: E402
import subset_kernels  # noqa: E402

ROOTS = ("isisdata", "isistestdata")

# Cubes that the tests read in full, but whose results the tests only check in
# a small region. These keep only the tiles of the listed 1-based, inclusive
# (first sample, last sample, first line, last line) windows; the rest reads
# back as Null.
WINDOW_OVERRIDES = {
    # apollocal is per pixel (out = f(in, flat)) and
    # ApolloCube.FunctionalTestApollocalDefault checks only the brick around the
    # first reseau at (200, 200); the 2 GB flatfield is cut to the tiles there.
    "isisdata/apollo15/calibration/METRIC_flatfield.cub": [(129, 384, 129, 384)],
}

# Cubes read with multi-band bricks in audits that predate the band count.
ALL_BANDS = {
    "isisdata/lro/calibration/WAC_global_7bands_1x1_wbhs70NS_const_each_pole.0001.cub",
}

# Kernels queried at times no audit records (fixtures that furnsh kernels and
# call SpiceRotation/SpicePosition directly). ET windows, from the test code.
KERNEL_WINDOWS = {
    # SpiceRotationTests.cpp / SensorUtilWrappersTests.cpp: MGS MOC epoch and
    # the Io PCK epoch
    "isistestdata/isis/src/base/unitTestData/kernels/de405.bsp":
        [(-69382819.0, -69382512.0), (-15839262.24291, -15839262.24291)],
}

# Cubes copied whole although large.
COPY_OVERRIDES = set()

# Large text tables trimmed to the lines the tests look up (lookups for
# these keys are unchanged; others behave as missing entries).
LINE_TRIMS = {
    # marci2isis looks up its product ID; these are the MARCI products the
    # Marci2Isis and GdalVsiImport tests ingest
    "isisdata/mro/calibration/marci/varexp.tab": (
        "P07_003640_2331_MA_00N288W", "T02_001251_1292_MU_00N237W",
        "MOI_000009_0294_MU_00N044W", "G21_026226_0772_MA_00N247W"),
}

# Files replaced by generated stand-ins (make_synthetic_data.py) because the
# tests only need something of the same kind at that path.
# Opened when present but not needed: the tests pass without them.
OPTIONAL = {
    # SpiceQL probes its local kernel database; without it, it uses the
    # kernels the test names directly (CaminfoCsv passes without it)
    "isisdata/base/spiceqldb.hdf",
}

SYNTHETIC = {
    # PsmrtsSpiceinitPriorityTest needs a regional NAIF DSK that the center
    # ray misses; a 33x33 resampling of the 70 MB DTM keeps its descriptor.
    "isisdata/osirisrex/kernels/dsk/bennu_l_00050mm_alt_dtm_1148n05547_v021.bds":
        ("decimate-dsk", {"grid": 33}),
    # Cam2CamOffbody and two Phocube tests ray-trace the 113 MB global Bennu
    # model; a 4610-vertex closed resampling keeps the shape and descriptor.
    "isisdata/osirisrex/kernels/dsk/bennu_g_00880mm_alt_obj_0000n00000_v020.bds":
        ("decimate-dsk", {"grid": 48}),
    # BulletDskShapeTests.SingleSegment loads one-segment Itokawa (4.7 MB).
    "isistestdata/isis/src/base/unitTestData/hay_a_amica_5_itokawashape_v1_0_64q.bds":
        ("decimate-dsk", {"grid": 24}),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audit-dir", required=True)
    ap.add_argument("--isisdata", required=True)
    ap.add_argument("--isistestdata", required=True)
    ap.add_argument("--dest", required=True)
    ap.add_argument("--max-copy", type=int, default=1024 * 1024)
    ap.add_argument("--max-sparse", type=int, default=5 * 1024 * 1024,
                    help="sparse cubes larger than this are reported as needs-synthetic")
    ap.add_argument("--margin", type=float, default=120.0, help="kernel window margin, seconds")
    ap.add_argument("--previous", help="earlier gtestData tree; referenced files missing from "
                    "the source data areas are copied from it")
    ap.add_argument("--exclude", nargs="*", default=[],
                    help="relative paths (root/rel) to leave out, e.g. replaced by synthetic data")
    args = ap.parse_args()

    src = {"isisdata": os.path.abspath(args.isisdata), "isistestdata": os.path.abspath(args.isistestdata)}
    audit = os.path.join(args.audit_dir, "audit.tsv")
    reads = os.path.join(args.audit_dir, "reads.tsv")
    kaudit = os.path.join(args.audit_dir, "kernels.tsv")
    oaudit = os.path.join(args.audit_dir, "opens.tsv")
    opens = [oaudit] if os.path.exists(oaudit) else []

    # Files referenced, by (root, rel) -> tests
    refs = collections.defaultdict(set)
    for row in csv.reader(open(audit), delimiter="\t"):
        if len(row) < 3:
            continue
        for root, base in src.items():
            if row[2].startswith(base + "/"):
                refs[(root, os.path.normpath(row[2][len(base) + 1:]))].add(row[0])
    loaded = set()
    for row in csv.reader(open(kaudit), delimiter="\t"):
        if len(row) >= 3 and row[1] in ("LOAD", "ALE"):
            loaded.update(row[2:])
    # Files actually opened (any reader: CSPICE, GDAL, Qt, Bullet); these are
    # needed even when no FileName expansion was logged for them.
    opened = set()
    for path in opens:
        for row in csv.reader(open(path), delimiter="\t"):
            if len(row) == 2:
                p = os.path.normpath(row[1])
                opened.add(p)
                for root, base in src.items():
                    if p.startswith(base + "/"):
                        refs[(root, p[len(base) + 1:])].add(row[0])
    loaded |= {p for p in opened if p.lower().endswith((".bsp", ".bc", ".bpc", ".bds"))}
    read_files = {row[1] for row in csv.reader(open(reads), delimiter="\t") if len(row) >= 7}

    manifest = []
    kernels_to_subset = set()
    for (root, rel), tests in sorted(refs.items()):
        path = os.path.join(src[root], rel)
        dest = os.path.join(args.dest, root, rel)
        if f"{root}/{rel}" in args.exclude or f"{root}/{rel}" in OPTIONAL:
            continue
        if not os.path.isfile(path):
            prev = os.path.join(args.previous, root, rel) if args.previous else None
            if prev and os.path.isfile(prev):  # not in the local source; reuse the earlier copy
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copyfile(prev, dest)
                manifest.append((f"{root}/{rel}", os.path.getsize(prev), "copy", tests))
            continue
        size = os.path.getsize(path)
        key = f"{root}/{rel}"
        if key in SYNTHETIC:
            kind, kwargs = SYNTHETIC[key]
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if kind == "decimate-dsk":
                make_synthetic_data.decimate_dsk(path, dest, **kwargs)
            manifest.append((key, os.path.getsize(dest), f"synthetic ({kind})", tests))
            continue
        if key in LINE_TRIMS:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(path, encoding="latin1") as f, open(dest, "w", encoding="latin1") as o:
                o.writelines(l for l in f if any(k in l for k in LINE_TRIMS[key]))
            manifest.append((key, os.path.getsize(dest), "trim", tests))
            continue
        if key in COPY_OVERRIDES:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(path, dest)
            manifest.append((key, size, "copy", tests))
            continue
        lpath = path.lower()  # kernel extensions come in either case (e.g. CATT_*.BC)
        binary_kernel = lpath.endswith((".bsp", ".bc", ".bpc", ".bds"))
        if binary_kernel and path not in loaded:
            # only path-expanded (kernel database scans); never opened
            manifest.append((f"{root}/{rel}", size, "unused-kernel", tests))
            continue
        # Loaded binary kernels are always cut to their query windows (exact, and
        # it drops kernels that are only scanned); large SCLKs are trimmed.
        # Kernel databases are parsed by KernelDb rather than loaded, so large
        # ones are trimmed whenever they are referenced.
        if ((path in loaded and (lpath.endswith((".bsp", ".bc", ".bpc")) or
                                 (lpath.endswith(".tsc") and size > args.max_copy))) or
                (lpath.endswith(".db") and size > args.max_copy)):
            kernels_to_subset.add(path)
            continue
        # Cubes whose pixels are never read (labels, tables or camera only,
        # e.g. error-path inputs) keep just their label and blobs, even when
        # small enough to copy.
        label_only = (path.endswith(".cub") and 64 * 1024 < size <= args.max_copy
                      and path not in read_files and key not in WINDOW_OVERRIDES)
        if size <= args.max_copy and not label_only:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.copyfile(path, dest)
            manifest.append((f"{root}/{rel}", size, "copy", tests))
        elif (label_only or path in read_files or key in WINDOW_OVERRIDES or
              (path.endswith(".cub") and path in opened)):
            # cubes whose pixels are never read keep just their label and tables
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            override = WINDOW_OVERRIDES.get(f"{root}/{rel}")
            try:
                if override:
                    make_sparse_cube.build(path, dest, [], override)
                else:
                    # Very large cubes (global DEMs) are read at scattered
                    # points: 32-pixel blocks keep far less around each read.
                    make_sparse_cube.build(path, dest, [reads], all_bands=key in ALL_BANDS,
                                           block=32 if size > 64 * 1024 * 1024 else None)
            except Exception as e:  # unsupported layout and the like
                manifest.append((f"{root}/{rel}", size, f"needs-synthetic ({e})", tests))
                continue
            if os.path.getsize(dest) > args.max_sparse:
                os.remove(dest)
                manifest.append((f"{root}/{rel}", size, "needs-synthetic (sparse too large)", tests))
            else:
                manifest.append((f"{root}/{rel}", os.path.getsize(dest), "sparse", tests))
        elif path in loaded or path in opened:
            manifest.append((f"{root}/{rel}", size, "needs-synthetic (large file read in full)", tests))
        else:
            manifest.append((f"{root}/{rel}", size, "unused-large", tests))

    for root in ROOTS:
        by_path = {os.path.join(src[root], r): t for (rt, r), t in refs.items() if rt == root}
        extra = {os.path.join(src[r.split("/", 1)[0]], r.split("/", 1)[1]): w
                 for r, w in KERNEL_WINDOWS.items() if r.startswith(root + "/")}
        report = subset_kernels.subset_all(
            [kaudit], src[root], os.path.join(args.dest, root), args.margin,
            kernels={k for k in kernels_to_subset if k.startswith(src[root] + "/")},
            opens=opens, extra_windows=extra,
            default_lsk=os.path.join(src["isisdata"], "base", "kernels", "lsk", "naif0012.tls"),
            # test-data kernels are small purpose-built files that fixtures query
            # at times no audit records; copy them rather than stub them
            stub_windowless=(root == "isisdata"), stub_larger_than=args.max_copy)
        for method, rel, detail in report:
            dest = os.path.join(args.dest, root, rel)
            size = os.path.getsize(dest) if os.path.exists(dest) else 0
            tests = by_path.get(os.path.join(src[root], rel), set())
            source = os.path.join(src[root], rel)
            exact = method in ("ck", "spk", "pck", "sclk", "db", "ck-stub") and "skipped" not in detail
            if not exact and os.path.getsize(source) <= args.max_copy:
                # the cutter could not reproduce every segment; the original is small
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.copyfile(source, dest)
                manifest.append((f"{root}/{rel}", os.path.getsize(source), "copy", tests))
                continue
            if method == "ck-stub" and size == 0:
                manifest.append((f"{root}/{rel}", 0, "scan-only", tests))
                continue
            manifest.append((f"{root}/{rel}", size, method if exact else
                             f"needs-synthetic ({method}: {detail})", tests))

    with open(os.path.join(args.dest, "MANIFEST.tsv"), "w") as out:
        out.write("path\tbytes\tmethod\tsource\n")
        for path, size, method, _ in sorted(manifest):
            if method.startswith(("copy", "sparse", "ck", "spk", "pck", "sclk", "db", "synthetic", "trim")):
                root, rel = path.split("/", 1)
                var = "$ISISDATA" if root == "isisdata" else "$ISISTESTDATA"
                out.write(f"{path}\t{size}\t{method}\t{var}/{rel}\n")
    with open(os.path.join(args.audit_dir, "unresolved.tsv"), "w") as out:
        for path, size, method, tests in sorted(manifest):
            if method.startswith("needs-synthetic"):
                out.write(f"{path}\t{size}\t{method}\t{','.join(sorted(tests))}\n")
    counts = collections.Counter(m.split(" ")[0] for _, _, m, _ in manifest)
    print(dict(counts))


if __name__ == "__main__":
    main()
