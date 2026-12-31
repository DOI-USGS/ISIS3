Fixed `GdalIoHandler` reads of more than one band at a time, which placed every band's pixels in the first band of the buffer and returned invalid values for GDAL-backed cubes.
