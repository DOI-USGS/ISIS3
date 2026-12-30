# gtest data subset

`runISISTests` points `ISISDATA` and `ISISTESTDATA` at `isisdata/` and
`isistestdata/` in this directory (see `IsisTestMain.cpp`), so the gtests run
without the full ISIS data areas and without network access. To run against
your own data areas instead, set `ISIS_GTEST_USE_ENV_DATA=1`.

Nothing here is generated or downloaded while the tests run. The tree is
built ahead of time by `isis/scripts/gtest_data/build_gtest_data.py` from the
full data areas. Each file is either an exact reproduction of what the tests
read from the original, or a small stand-in that exercises the same code:

| method | what it is |
|---|---|
| `copy` | the original file (files up to 1 MiB) |
| `sparse` | a full-size cube that keeps only the tiles the tests read, value for value; other tiles read back as Null. `NAME.cub` is the original ISIS label with its tables and other blobs attached; its `^Core` points at `NAME.cub.tif`, a sparse GeoTIFF that holds the pixels (`make_sparse_cube.py`). Cubes whose pixels are never read keep no tiles at all; very large cubes read at scattered points (the global DEMs) use 32-pixel blocks so little is kept around each read |
| `spk`, `ck`, `pck` | the original kernel cut to the time windows the tests query, plus a margin, two minutes for spacecraft and one day for natural bodies (apps query the Sun and planets hours outside the camera cache); values inside the windows are bit-identical (`subset_kernels.py`) |
| `sclk` | an SCLK kernel with only the coefficient rows that bracket the test epochs; conversions at those epochs are unchanged |
| `db` | a kernel database keeping only the selections whose times overlap the test windows |
| `ck-stub` | a CK the tests only load or scan (kerneldbgen, KernelDb coverage): every segment keeps its first and last records, so instruments, frames and coverage are unchanged |
| `trim` | a large text table cut to the lines for the products the tests ingest |
| `synthetic` | a generated replacement; the DSKs are coarse resamplings of the originals with the same descriptor (`make_synthetic_data.py`), so tests that use them have expected values for the resampled shape |

`MANIFEST.tsv` lists every file with its method and source. Tests that check
the code's behavior rather than specific mission data use generated inputs
instead (for example `UnitTestImagePolygonBoundary` uses the target
ellipsoid rather than the 500 MB Mercury DEM).

## Rebuilding the tree

1. Build ISIS and `runISISTests`, and build the open() audit shim:
   `cc -dynamiclib -O2 -o libopenaudit.dylib isis/scripts/gtest_data/openaudit.c`
   (Linux: `cc -shared -fPIC -O2 -o libopenaudit.so ... -ldl`).
2. From the build's `tests` directory, run the gtests against the full data
   with every audit on (`DataAudit.h` describes the formats):
   ```
   ISIS_GTEST_USE_ENV_DATA=1 ISISDATA=/data/isis_data ISISTESTDATA=/data/isis_testData \
   ISIS_DATA_AUDIT=$A/audit.tsv ISIS_READ_AUDIT=$A/reads.tsv ISIS_READ_AUDIT_MATCH=/data/ \
   ISIS_KERNEL_AUDIT=$A/kernels.tsv \
   ISIS_OPEN_AUDIT=$A/opens.tsv ISIS_OPEN_AUDIT_MATCH=/data/ \
   DYLD_INSERT_LIBRARIES=$PWD/libopenaudit.dylib \
     ctest -R '.' -E '(_app_|_unit_|_module_)' -j 8
   ```
3. Generate the tree into an empty directory, then replace `isisdata/`,
   `isistestdata/` and `MANIFEST.tsv` here with the result:
   ```
   isis/scripts/gtest_data/build_gtest_data.py --audit-dir $A \
       --isisdata /data/isis_data --isistestdata /data/isis_testData \
       --previous isis/tests/data/gtestData --dest /tmp/gtestData
   ```
   Files still needing a generated replacement are listed in
   `$A/unresolved.tsv`; the tables at the top of `build_gtest_data.py`
   (`SYNTHETIC`, `LINE_TRIMS`, `KERNEL_WINDOWS`, `OPTIONAL`, ...) say how
   the special cases are handled. `--previous` keeps files that are missing from the
   local data areas.
4. Run the gtests with `ISISDATA`/`ISISTESTDATA` unset and compare the
   results with step 2.
