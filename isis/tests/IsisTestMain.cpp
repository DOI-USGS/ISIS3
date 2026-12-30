#include <gtest/gtest.h>

#include <cstdlib>

#include <QString>
#include <QTemporaryDir>

#include "Preference.h"

using namespace Isis;

namespace {
  /**
   * Sets ISIS_DATA_AUDIT_CONTEXT to the running test's name so that the data
   * area audit (ISIS_DATA_AUDIT, see FileName) can attribute each path.
   */
  class DataAuditListener : public ::testing::EmptyTestEventListener {
    void OnTestStart(const ::testing::TestInfo &info) override {
      std::string name = std::string(info.test_suite_name()) + "." + info.name();
      setenv("ISIS_DATA_AUDIT_CONTEXT", name.c_str(), 1);
    }
    void OnTestEnd(const ::testing::TestInfo &) override {
      setenv("ISIS_DATA_AUDIT_CONTEXT", "", 1);
    }
  };
}

int main(int argc, char **argv) {
   // The gtests read mission data only from the committed subset in
   // data/gtestData (see data/gtestData/README.md), so they behave the same
   // with or without a local ISISDATA/ISISTESTDATA. Set
   // ISIS_GTEST_USE_ENV_DATA=1 to use the environment's data areas instead.
   const char *useEnvData = getenv("ISIS_GTEST_USE_ENV_DATA");
   if (useEnvData == NULL || QString(useEnvData) != "1") {
     QString dataRoot = QString(_SOURCE_PREFIX) + "/data/gtestData";
     setenv("ISISDATA", (dataRoot + "/isisdata").toLatin1().data(), 1);
     setenv("ISISTESTDATA", (dataRoot + "/isistestdata").toLatin1().data(), 1);
   }

   Isis::Preference::Preferences(true);

    // Setup gdal drivers and error handler
    GDALAllRegister();
    CPLSetErrorHandler(CPLQuietErrorHandler);

   // Keep SpiceQL from generating a new cache directory per test process
   QTemporaryDir spiceqlCache;
   if (spiceqlCache.isValid() && getenv("SPICEQL_CACHE_DIR") == NULL) {
     setenv("SPICEQL_CACHE_DIR", spiceqlCache.path().toLatin1().data(), 1);
   }

   ::testing::InitGoogleTest(&argc, argv);
   if (getenv("ISIS_DATA_AUDIT") != NULL) {
     ::testing::UnitTest::GetInstance()->listeners().Append(new DataAuditListener);
   }
   return RUN_ALL_TESTS();
}
