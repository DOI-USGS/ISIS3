#!/usr/bin/env python3
"""Cut SPICE SPK and CK kernels down to the time windows the gtests use.

Developer tool for building the committed gtest data tree. Tests query a few
seconds to minutes of ephemeris and pointing, but the kernels they load span
years (mar097.bsp is 470 MB; LRO CKs are over 1 GB). This tool writes, for
each binary kernel a test loads, a kernel with the same name that covers only
the windows those tests query, plus a margin:

  * SPK: spkmerge copies whole ephemeris records covering each window, so
    states inside the windows are bit-identical to the source.
  * binary PCK type 2: the Chebyshev records covering each window, unchanged.
  * SCLK type 1 text kernels: only the coefficient rows bracketing each window.
  * kernel databases: only the Selection groups overlapping the windows.
  * CK types 2 and 3: the original pointing records inside each window (plus
    one record on each side) are written back unchanged with ckw02/ckw03, with
    an interpolation-interval start at the first record of each kept run so
    nothing is interpolated across a removed gap. Pointing inside the windows
    is identical to the source. Other CK types are reported and skipped.

Input is a kernel audit (ISIS_KERNEL_AUDIT, temporary instrumentation, see
isis/tests/data/gtestData/README.md): TSV rows of
  <test>  LOAD   <kernel path>
  <test>  ALE    <kernel path> <kernel path> ...
  <test>  CACHE  <start ET> <end ET>
A kernel loaded by a test gets that test's CACHE windows.

Usage:
  subset_kernels.py --audit kernels.tsv --source-root /path/isis_data \
      --dest-root isis/tests/data/gtestData/isisdata [--margin 120] [--only REGEX]
"""

import argparse
import collections
import os
import re
import subprocess
import sys
import tempfile

import spiceypy as sp

TEXT_EXT = (".tls", ".tsc", ".tf", ".ti", ".tpc", ".tm")
# Kernels this tool can cut to time windows
SUBSETTABLE = (".bsp", ".bc", ".bpc", ".tsc", ".db")


def read_audit(paths, opens=()):
    """Kernel audit rows, plus optional open audits (rows of <test> <path>) whose
    opened files count as loaded by that test."""
    loads = collections.defaultdict(set)    # test -> kernel paths
    windows = collections.defaultdict(list)  # test -> [(et0, et1)]
    for path in opens:
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) == 2:
                loads[p[0]].add(os.path.normpath(p[1]))
    for path in paths:
        for line in open(path):
            p = line.rstrip("\n").split("\t")
            if len(p) < 3:
                continue
            test, kind = p[0], p[1]
            if kind in ("LOAD", "ALE"):
                loads[test].update(k for k in p[2:] if k)
            elif kind == "CACHE":
                windows[test].append((float(p[2]), float(p[3])))
    return loads, windows


def merge(wins, margin):
    out = []
    for a, b in sorted((a - margin, b + margin) for a, b in wins):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def tdb(et):
    return sp.timout(et, "YYYY MON DD HR:MN:SC.###### TDB ::TDB")


def subset_spk(src, dst, wins, lsk, body_wins=None):
    """Cut SRC to WINS (ET pairs). BODY_WINS, if given, maps a body-selection
    predicate to its own windows: e.g. spacecraft (negative NAIF ids) narrow,
    natural bodies (Sun, planets, satellites) wide."""
    cfg = [f"LEAPSECONDS_KERNEL = {lsk}", f"SPK_KERNEL = {dst}"]
    groups = [(None, wins)]
    if body_wins:
        bodies = [int(b) for b in sp.spkobj(src)]
        groups = [([b for b in bodies if pick(b)], w) for pick, w in body_wins]
        groups = [(ids, w) for ids, w in groups if ids]
    for ids, ws in groups:
        for a, b in ws:
            cfg += [f"  SOURCE_SPK_KERNEL = {src}"]
            if ids is not None:
                cfg += [f"    BODIES = {', '.join(str(i) for i in ids)}"]
            cfg += [f"    BEGIN_TIME = {tdb(a)}", f"    END_TIME = {tdb(b)}"]
    with tempfile.NamedTemporaryFile("w", suffix=".cmd", delete=False) as f:
        f.write("\n".join(cfg) + "\n")
        cmd = f.name
    try:
        if os.path.exists(dst):
            os.remove(dst)
        r = subprocess.run(["spkmerge", cmd], capture_output=True, text=True)
        if r.returncode != 0 or not os.path.exists(dst):
            raise RuntimeError(f"spkmerge failed for {src}: {r.stdout[-800:]}{r.stderr[-400:]}")
    finally:
        os.remove(cmd)


def segments(path):
    handle = sp.dafopr(path)
    sp.dafbfs(handle)
    out = []
    while sp.daffna():
        dc, ic = sp.dafus(sp.dafgs(), 2, 6)
        out.append((list(dc), [int(v) for v in ic], sp.dafgn()))
    return handle, out


def gda(handle, first, last):
    """Doubles at DAF addresses first..last (inclusive) as a list."""
    if last < first:
        return []
    return list(sp.dafgda(handle, first, last))


class Epochs:
    """Sorted epochs stored at DAF address `addr` (n values) with a directory of
    every 100th epoch after them, read lazily so huge segments stay cheap."""

    def __init__(self, handle, addr, n):
        self.h, self.addr, self.n = handle, addr, n
        self.dir = gda(handle, addr + n, addr + n + (n - 1) // 100 - 1)
        self.cache = {}

    def block(self, k):
        if k not in self.cache:
            lo = k * 100
            self.cache[k] = gda(self.h, self.addr + lo, self.addr + min(self.n, lo + 100) - 1)
        return self.cache[k]

    def __getitem__(self, i):
        return self.block(i // 100)[i % 100]

    def first_ge(self, t):
        """Index of the first epoch >= t (n if none)."""
        import bisect
        k = bisect.bisect_left(self.dir, t)
        blk = self.block(k) if k * 100 < self.n else []
        j = bisect.bisect_left(blk, t)
        return k * 100 + j if j < len(blk) else min(self.n, (k + 1) * 100)


def runs_for(ep, ticks):
    """Index runs covering each tick window, plus one record on each side."""
    runs = []
    for a, b in ticks:
        i0 = ep.first_ge(a)
        i1 = ep.first_ge(b)  # first epoch >= b (kept as the right neighbor)
        lo, hi = max(0, i0 - 1), min(ep.n - 1, i1)
        if lo <= hi and not (i0 == ep.n and i0 - 1 < 0):
            runs.append((lo, hi))
    return merge_runs(runs)


def ck_clock(inst):
    """The SCLK id CSPICE uses for CK instrument INST: the kernel pool's
    CK_<inst>_SCLK (e.g. MRO CRISM -74012 -> -74999, the high-resolution
    clock), else the truncated spacecraft id (-85600 -> -85)."""
    try:
        return int(sp.gipool(f"CK_{inst}_SCLK", 0, 1)[0])
    except Exception:  # not in the pool
        return int(inst / 1000) if abs(inst) > 999 else inst


def subset_ck(src, dst, wins_et):
    handle, segs = segments(src)
    if os.path.exists(dst):
        os.remove(dst)
    out = sp.ckopn(dst, "gtest subset", 0)
    written, skipped = 0, []
    try:
        for dc, ic, segid in segs:
            inst, ref, ctype, avflag, b0, b1 = ic
            frame = sp.frmnam(ref)
            if not frame:
                skipped.append(f"{segid}: frame {ref} unknown (load its FK)")
                continue
            sc = ck_clock(inst)
            ticks, err = [], None
            if wins_et is None:  # stub: just the segment's two ends
                ticks = [(dc[0], dc[0]), (dc[1], dc[1])]
            for a, b in (wins_et or []):
                try:
                    ticks.append((sp.sce2c(sc, a), sp.sce2c(sc, b)))
                except sp.stypes.SpiceyError as e:  # window outside the clock's range
                    err = e
            if not ticks and wins_et is not None and err is not None:
                skipped.append(f"{segid}: no usable SCLK window for {sc} ({err.short})")
                continue
            ticks = [(a, b) for a, b in ticks if b >= dc[0] and a <= dc[1]]
            if wins_et is not None and not ticks:
                continue
            if not ticks:
                continue
            if ctype == 3:
                nint, n = (int(v) for v in gda(handle, b1 - 1, b1))
                psiz = 7 if avflag else 4
                ep = Epochs(handle, b0 + n * psiz, n)
                saddr = b0 + n * psiz + n + (n - 1) // 100
                starts = Epochs(handle, saddr, nint)
                runs = runs_for(ep, ticks)
                if not runs:
                    continue
                sclk, quats, avvs, ist = [], [], [], []
                for i0, i1 in runs:
                    rec = gda(handle, b0 + i0 * psiz, b0 + (i1 + 1) * psiz - 1)
                    eps = [ep[i] for i in range(i0, i1 + 1)]
                    ist.append(eps[0])
                    j = starts.first_ge(eps[0])
                    while j < nint and starts[j] <= eps[-1]:
                        if starts[j] > eps[0]:
                            ist.append(starts[j])
                        j += 1
                    for r in range(i1 - i0 + 1):
                        quats.append(rec[r * psiz:r * psiz + 4])
                        avvs.append(rec[r * psiz + 4:r * psiz + 7] if avflag else [0.0, 0.0, 0.0])
                    sclk += eps
                sp.ckw03(out, sclk[0], sclk[-1], inst, frame, bool(avflag), segid,
                         len(sclk), sclk, quats, avvs, len(ist), sorted(set(ist)))
                written += 1
            elif ctype == 2:
                L = b1 - b0 + 1
                n = next(k for k in range(max(1, (L * 100) // 1001 - 2), L + 1)
                         if 10 * k + (k - 1) // 100 == L)
                st = Epochs(handle, b0 + 8 * n, n)
                st.dir = gda(handle, b0 + 10 * n, b0 + 10 * n + (n - 1) // 100 - 1)
                runs = runs_for(st, ticks)
                rows = []
                for i0, i1 in runs:
                    rec = gda(handle, b0 + 8 * i0, b0 + 8 * (i1 + 1) - 1)
                    stop = gda(handle, b0 + 9 * n + i0, b0 + 9 * n + i1)
                    for r in range(i1 - i0 + 1):
                        rows.append((st[i0 + r], stop[r], rec[8 * r:8 * r + 4],
                                     rec[8 * r + 4:8 * r + 7], rec[8 * r + 7]))
                if not rows:
                    continue
                sp.ckw02(out, rows[0][0], rows[-1][1], inst, frame, segid, len(rows),
                         [r[0] for r in rows], [r[1] for r in rows], [r[2] for r in rows],
                         [r[3] for r in rows], [r[4] for r in rows])
                written += 1
            elif ctype == 5 and wins_et is None:
                # stub only: the packets of the segment's first and last
                # interpolation windows (CK type 5 trailer: seconds per tick,
                # subtype, window size, interval count, packet count)
                rate, subtype, wnsize, nints, n = gda(handle, b1 - 4, b1)
                subtype, wnsize, n = int(subtype), int(wnsize), int(n)
                psiz = {0: 8, 1: 4, 2: 14, 3: 7}[subtype]
                degree = 2 * wnsize - 1 if subtype in (0, 2) else wnsize - 1
                ep = Epochs(handle, b0 + n * psiz, n)
                keep = sorted(set(range(min(wnsize, n))) | set(range(max(0, n - wnsize), n)))
                if len(keep) < 2:
                    continue
                packets = [gda(handle, b0 + i * psiz, b0 + (i + 1) * psiz - 1) for i in keep]
                sclk = [ep[i] for i in keep]
                # one interval per kept block, so nothing interpolates across the gap
                starts = [sclk[0]] + ([sclk[wnsize]] if len(keep) == 2 * wnsize else [])
                sp.ckw05(out, subtype, degree, sclk[0], sclk[-1], inst, frame, bool(avflag), segid,
                         sclk, packets, rate, len(starts), starts)
                written += 1
            else:
                skipped.append(f"{segid}: CK type {ctype} not supported")
    finally:
        if written:
            sp.ckcls(out)
        else:
            sp.dafcls(out)  # ckcls rejects a CK with no segments
        sp.dafcls(handle)
    if written == 0 and os.path.exists(dst):
        os.remove(dst)
    return written, skipped


def subset_pck(src, dst, wins_et):
    """Binary PCK type 2: keep the Chebyshev records covering each window."""
    handle = sp.dafopr(src)
    sp.dafbfs(handle)
    segs = []
    while sp.daffna():
        dc, ic = sp.dafus(sp.dafgs(), 2, 5)
        segs.append((list(dc), [int(v) for v in ic], sp.dafgn()))
    if os.path.exists(dst):
        os.remove(dst)
    out = sp.pckopn(dst, "gtest subset", 0)
    written, skipped = 0, []
    try:
        for dc, ic, segid in segs:
            body, ref, ptype, b0, b1 = ic
            if ptype != 2:
                skipped.append(f"{segid}: PCK type {ptype} not supported")
                continue
            init, intlen, rsize, n = gda(handle, b1 - 3, b1)
            rsize, n = int(rsize), int(n)
            deg = (rsize - 2) // 3 - 1
            idx = set()
            for a, b in wins_et:
                if b < dc[0] or a > dc[1]:
                    continue
                i0 = max(0, int((a - init) // intlen))
                i1 = min(n - 1, int((b - init) // intlen))
                idx.update(range(i0, i1 + 1))
            for i0, i1 in merge_runs([(i, i) for i in sorted(idx)]):
                cdata = []
                for i in range(i0, i1 + 1):
                    rec = gda(handle, b0 + i * rsize, b0 + (i + 1) * rsize - 1)
                    cdata += rec[2:]
                first, last = init + i0 * intlen, init + (i1 + 1) * intlen
                sp.pckw02(out, body, sp.frmnam(ref), first, last, segid, intlen,
                          i1 - i0 + 1, deg, cdata, first)
                written += 1
    finally:
        if written:
            sp.pckcls(out)
        else:
            sp.dafcls(out)
        sp.dafcls(handle)
    if written == 0 and os.path.exists(dst):
        os.remove(dst)
    return written, skipped


def subset_sclk(src, dst, wins_et):
    """SCLK type 1 text kernel: keep only the coefficient rows that bracket each
    window. Conversions inside the windows use exactly the same rows."""
    text = open(src, encoding="latin1").read()
    pat = re.compile(r"(SCLK01_COEFFICIENTS_(\d+)\s*=\s*\()(.*?)(\))", re.S)
    kept_total = 0

    def trim(m):
        nonlocal kept_total
        sc = -int(m.group(2))
        vals = m.group(3).split()
        rows = [vals[i:i + 3] for i in range(0, len(vals) - len(vals) % 3, 3)]
        ticks = [float(r[0].replace("D", "E")) for r in rows]
        keep = set()
        for a, b in wins_et:
            try:
                t0, t1 = sp.sce2c(sc, a), sp.sce2c(sc, b)
            except sp.stypes.SpiceyError:
                continue  # window outside this clock's range (fixture with fake times)
            import bisect
            lo = max(0, bisect.bisect_right(ticks, t0) - 1)
            hi = min(len(rows) - 1, bisect.bisect_left(ticks, t1))
            keep.update(range(lo, hi + 1))
        keep.add(0)  # the first row anchors the partition
        kept = [rows[i] for i in sorted(keep)]
        kept_total += len(kept)
        body = "\n".join("    " + "  ".join(r) for r in kept)
        return f"{m.group(1)}\n{body}\n{m.group(4)}"

    new = pat.sub(trim, text)
    note = ("\\begintext\n\nThis copy was cut down for the ISIS gtests: only the "
            "SCLK01_COEFFICIENTS rows bracketing the test epochs are kept.\n\n")
    first, nl, rest = new.partition("\n")
    with open(dst, "w", encoding="latin1") as f:
        if first.startswith("KPL/"):  # the file-type line must stay first
            f.write(first + nl + note + rest)
        else:
            f.write(note + new)
    return kept_total


def subset_db(src, dst, wins_et, margin=86400.0):
    """Kernel database (kernels.????.db): keep the Selection groups whose Time
    ranges overlap a window (plus margin) and every group without times, so
    KernelDb picks the same kernels for the test epochs."""
    text = open(src, encoding="latin1").read()
    wins = merge(wins_et, margin)
    group = re.compile(r"^[ \t]*Group = Selection\b.*?^[ \t]*End_Group[ \t]*\n", re.M | re.S)
    tim = re.compile(r'Time\s*=\s*\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*\)', re.S)
    kept = dropped = 0

    def keep(m):
        nonlocal kept, dropped
        ranges = tim.findall(m.group(0))
        if not ranges:
            kept += 1
            return m.group(0)
        for a, b in ranges:
            try:
                t0, t1 = sp.str2et(a), sp.str2et(b)
            except sp.stypes.SpiceyError:
                kept += 1
                return m.group(0)
            if any(t0 <= w1 and t1 >= w0 for w0, w1 in wins):
                kept += 1
                return m.group(0)
        dropped += 1
        return ""

    new = group.sub(keep, text)
    new = re.sub(r"\n{3,}", "\n\n", new)
    with open(dst, "w", encoding="latin1") as f:
        f.write(new)
    return kept, dropped


def stub_ck(src, dst):
    """A CK with every original segment reduced to its first and last pointing
    records: same instruments, frames and segment time spans, almost no data.
    For kernels that are only scanned (kerneldbgen, KernelDb coverage checks)."""
    return subset_ck(src, dst, None)


def merge_runs(runs):
    out = []
    for a, b in sorted(runs):
        if out and a <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--audit", nargs="+", required=True)
    ap.add_argument("--opens", nargs="*", default=[], help="open audits (test, path) counted as loads")
    ap.add_argument("--source-root", required=True)
    ap.add_argument("--dest-root", required=True)
    ap.add_argument("--margin", type=float, default=120.0, help="seconds added to each side of a window")
    ap.add_argument("--only", help="only kernels whose path matches this regex")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    for r in subset_all(args.audit, args.source_root, args.dest_root, args.margin,
                        args.only, args.dry_run, opens=args.opens):
        print("\t".join(r))


def subset_all(audit, source_root, dest_root, margin=120.0, only=None, dry_run=False, kernels=None,
               opens=(), spk_margin=86400.0, extra_windows=None, default_lsk=None,
               stub_windowless=True, stub_larger_than=None):
    """Subset every binary kernel the audit shows loaded (or just `kernels`).
    SPK segments of natural bodies get `spk_margin`; spacecraft get `margin`.
    Returns report rows (method, relative path, detail)."""
    args = argparse.Namespace(audit=audit, source_root=source_root, dest_root=dest_root,
                              margin=margin, only=only, dry_run=dry_run)
    loads, windows = read_audit(args.audit, opens)
    src_root = os.path.abspath(args.source_root)
    per_kernel = collections.defaultdict(lambda: [[], set()])  # kernel -> [windows, support kernels]
    for test, test_kernels in loads.items():
        support = {k for k in test_kernels if k.lower().endswith(TEXT_EXT)}
        for k in test_kernels:
            if k.lower().endswith(SUBSETTABLE) and k.startswith(src_root + "/"):
                if args.only and not re.search(args.only, k):
                    continue
                if kernels is not None and k not in kernels:
                    continue
                per_kernel[k][0] += windows.get(test, [])
                per_kernel[k][1] |= support

    for k, wins in (extra_windows or {}).items():
        if k in per_kernel:
            per_kernel[k][0] += list(wins)
    report = []
    for k, (wins, support) in sorted(per_kernel.items()):
        rel = os.path.relpath(k, src_root)
        dst = os.path.join(args.dest_root, rel)
        stub = stub_windowless or (stub_larger_than is not None and os.path.getsize(k) > stub_larger_than)
        if not wins and k.lower().endswith(".bc") and stub and not args.dry_run:
            # loaded but never queried in a logged window: scanned only
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            n, skipped = stub_ck(k, dst)
            report.append(("ck-stub", rel, f"{os.path.getsize(k)} -> "
                           f"{os.path.getsize(dst) if os.path.exists(dst) else 0}, {n} segments"))
            continue
        # SPK records are cheap and other code (e.g. shadow, sun positions) may
        # query near but outside the camera cache, so SPKs get a wider margin.
        raw_wins = wins
        wins = merge(wins, args.margin)
        if not wins:
            report.append(("no-window", rel, ""))
            continue
        if args.dry_run:
            report.append(("would-subset", rel, f"{len(wins)} windows"))
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        sp.kclear()
        lsk = next((s for s in support if s.lower().endswith(".tls")),
                   default_lsk or os.path.join(src_root, "base", "kernels", "lsk", "naif0012.tls"))
        support = set(support) | {lsk}
        for s in sorted(support):
            sp.furnsh(s)
        try:
            if k.lower().endswith(".db"):
                kept, dropped = subset_db(k, dst, wins)
                report.append(("db", rel, f"{os.path.getsize(k)} -> {os.path.getsize(dst)}, "
                               f"kept {kept} selections, dropped {dropped}"))
            elif k.lower().endswith(".tsc"):
                n = subset_sclk(k, dst, wins)
                report.append(("sclk", rel, f"{os.path.getsize(k)} -> {os.path.getsize(dst)}, {n} rows"))
            elif k.lower().endswith(".bpc"):
                n, skipped = subset_pck(k, dst, wins)
                size = os.path.getsize(dst) if os.path.exists(dst) else 0
                report.append(("pck", rel, f"{os.path.getsize(k)} -> {size}, {n} segments"
                               + (f"; skipped {skipped}" if skipped else "")))
            elif k.lower().endswith(".bsp"):
                # Natural bodies (positive ids: Sun, planets, satellites) get the
                # wide margin, since apps query them hours outside the camera
                # cache (e.g. shadow's sun position); spacecraft stay narrow.
                wide = merge(raw_wins, max(args.margin, spk_margin))
                subset_spk(k, dst, wins, lsk,
                           body_wins=[(lambda b: b < 0, wins), (lambda b: b >= 0, wide)])
                report.append(("spk", rel, f"{os.path.getsize(k)} -> {os.path.getsize(dst)}"))
            else:
                n, skipped = subset_ck(k, dst, wins)
                if n == 0 and all("no usable SCLK" in x for x in skipped):
                    # no data in the test windows (or no loaded clock covers
                    # it), so CSPICE never evaluates it in these tests; it is
                    # only loaded or listed: keep a stub so the file exists
                    n, _ = stub_ck(k, dst)
                    report.append(("ck-stub", rel, f"{os.path.getsize(k)} -> "
                                   f"{os.path.getsize(dst)}, {n} segments (no clock loaded)"))
                    continue
                size = os.path.getsize(dst) if os.path.exists(dst) else 0
                report.append(("ck", rel, f"{os.path.getsize(k)} -> {size}, {n} segments"
                               + (f"; skipped {skipped}" if skipped else "")))
        except Exception as e:  # report and continue with the next kernel
            report.append(("error", rel, str(e)[:300]))
    return report


if __name__ == "__main__":
    main()
