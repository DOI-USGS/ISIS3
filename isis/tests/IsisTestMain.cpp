#include <gtest/gtest.h>
#include "Preference.h"

using namespace Isis;

int main(int argc, char **argv) {
   Isis::Preference::Preferences(true);

    // Setup gdal drivers and error handler
    GDALAllRegister();
    CPLSetErrorHandler(CPLQuietErrorHandler);

   ::testing::InitGoogleTest(&argc, argv);
   return RUN_ALL_TESTS();
}
