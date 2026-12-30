/** This is free and unencumbered software released into the public domain.

The authors of ISIS do not claim copyright on the contents of this file.
For more details about the LICENSE terms and the AUTHORS, you will
find files of those names at the top level of this repository. **/

/* SPDX-License-Identifier: CC0-1.0 */

#include "DataAudit.h"

#include <cstdlib>

#include <QByteArray>
#include <QFile>
#include <QMutex>
#include <QMutexLocker>
#include <QSet>
#include <QString>
#include <QStringList>

namespace Isis {
  namespace DataAudit {
    namespace {
      const char *target(const char *variable) {
        const char *value = getenv(variable);
        return (value && value[0] != '\0') ? value : NULL;
      }

      void append(const char *file, const QString &record) {
        static QMutex mutex;
        QMutexLocker lock(&mutex);
        QFile out(QString::fromLocal8Bit(file));
        if (out.open(QIODevice::WriteOnly | QIODevice::Append | QIODevice::Text)) {
          const char *context = getenv("ISIS_DATA_AUDIT_CONTEXT");
          out.write(QByteArray(context ? context : "") + "\t" + record.toUtf8() + "\n");
        }
      }
    }


    /**
     * Record a file name that resolved through a data area.
     *
     * @param original The file name before expansion
     * @param expanded The file name after expansion
     */
    void pathExpanded(const QString &original, const QString &expanded) {
      static const char *file = target("ISIS_DATA_AUDIT");
      if (file) {
        append(file, original + "\t" + expanded);
      }
    }


    /** Whether ISIS_READ_AUDIT is set (lets Cube::read skip the call cheaply). */
    bool readAuditEnabled() {
      static const char *file = target("ISIS_READ_AUDIT");
      return file != NULL;
    }


    /**
     * Record a pixel window read from a cube. Only cubes whose path contains
     * ISIS_READ_AUDIT_MATCH are recorded, and each window once per process.
     */
    void cubeRead(const QString &cubeFile, int sample, int line, int samples, int lines,
                  int band, int bands) {
      static const char *file = target("ISIS_READ_AUDIT");
      static const char *match = target("ISIS_READ_AUDIT_MATCH");
      if (!file || !match || !cubeFile.contains(QString::fromLocal8Bit(match))) {
        return;
      }
      QString record = QString("%1\t%2\t%3\t%4\t%5\t%6\t%7").arg(cubeFile).arg(sample).arg(line)
                           .arg(samples).arg(lines).arg(band).arg(bands);
      static QMutex mutex;
      static QSet<QString> seen;
      {
        const char *context = getenv("ISIS_DATA_AUDIT_CONTEXT");
        QString key = QString::fromLocal8Bit(context ? context : "") + "\t" + record;
        QMutexLocker lock(&mutex);
        if (seen.contains(key)) {
          return;
        }
        seen.insert(key);
      }
      append(file, record);
    }


    /** Whether ISIS_KERNEL_AUDIT is set (lets callers skip building records). */
    bool kernelAuditEnabled() {
      static const char *file = target("ISIS_KERNEL_AUDIT");
      return file != NULL;
    }


    /** Record a SPICE kernel loaded by ISIS. */
    void kernelLoaded(const QString &kernel) {
      static const char *file = target("ISIS_KERNEL_AUDIT");
      if (file) {
        append(file, "LOAD\t" + kernel);
      }
    }


    /** Record the kernels handed to ALE, which loads them itself. */
    void aleKernels(const QStringList &kernels) {
      static const char *file = target("ISIS_KERNEL_AUDIT");
      if (file) {
        append(file, "ALE\t" + kernels.join("\t"));
      }
    }


    /** Record a SPICE cache time window (ephemeris seconds, padding included). */
    void cacheWindow(double startEt, double endEt) {
      static const char *file = target("ISIS_KERNEL_AUDIT");
      if (file) {
        append(file, QString("CACHE\t%1\t%2").arg(startEt, 0, 'f', 6).arg(endEt, 0, 'f', 6));
      }
    }
  }
}
