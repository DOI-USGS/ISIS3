#ifndef DataAudit_h
#define DataAudit_h
/** This is free and unencumbered software released into the public domain.

The authors of ISIS do not claim copyright on the contents of this file.
For more details about the LICENSE terms and the AUTHORS, you will
find files of those names at the top level of this repository. **/

/* SPDX-License-Identifier: CC0-1.0 */

#include <QString>
#include <QStringList>

namespace Isis {
  /**
   * Records which ISIS data-area files a process uses, for building the
   * gtest data subset (isis/tests/data/gtestData). Every function is a no-op
   * unless its environment variable names an output file:
   *
   *   ISIS_DATA_AUDIT    file names resolved through a data area
   *                      ("<context>\t<original>\t<expanded>")
   *   ISIS_READ_AUDIT    pixel windows read from cubes whose path contains
   *                      ISIS_READ_AUDIT_MATCH
   *                      ("<context>\t<file>\t<sample>\t<line>\t<samples>\t<lines>\t<band>\t<bands>")
   *   ISIS_KERNEL_AUDIT  SPICE kernel loads and cache windows
   *                      ("<context>\tLOAD\t<file>", "<context>\tALE\t<file>...",
   *                       "<context>\tCACHE\t<start ET>\t<end ET>")
   *
   * The context is ISIS_DATA_AUDIT_CONTEXT; the gtest runner sets it to the
   * running test's name. See isis/tests/data/gtestData/README.md.
   *
   * @author 2026-12-29 Kelvin Rodriguez
   */
  namespace DataAudit {
    void pathExpanded(const QString &original, const QString &expanded);
    bool readAuditEnabled();
    void cubeRead(const QString &file, int sample, int line, int samples, int lines,
                  int band, int bands);
    bool kernelAuditEnabled();
    void kernelLoaded(const QString &file);
    void aleKernels(const QStringList &files);
    void cacheWindow(double startEt, double endEt);
  }
}

#endif
