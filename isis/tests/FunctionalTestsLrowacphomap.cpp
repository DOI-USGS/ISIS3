#include <memory>
#include <ostream>

#include <QString>
#include <QTemporaryDir>
#include <QVector>

#include "Cube.h"
#include "FileName.h"
#include "Histogram.h"
#include "IException.h"
#include "TestUtilities.h"
#include "UserInterface.h"

#include "gtest/gtest.h"

#include "lrowacphomap.h"

using namespace Isis;

static QString APP_XML = FileName("$ISISROOT/bin/xml/lrowacphomap.xml").expanded();

TEST(Lrowacphomap, FunctionalTestLrowacphomapWithBack) {
  QTemporaryDir tempDir;
  ASSERT_TRUE(tempDir.isValid());

  QString outCubeFileName = tempDir.path() + "/outTemp.cub";
  QString testCubeFileName = "data/lrowacphomap/M1181493219CE.vis.odd.reduced.cub";
  QString backplaneFileName = "data/lrowacphomap/back.reduced.cub";
  QString phoPvlFileName = "data/lrowacphomap/hapke_full_reformatted.pvl";
  QString paramMapFileName = "data/lrowacphomap/1x1_70NS_7b_wbhs_albflt_grid_geirist_tcorrect.reduced.cub";

  QVector<QString> args = {"from=" + testCubeFileName + "+1",
                           "to=" + outCubeFileName,
                           "backplane=" + backplaneFileName,
                           "phoa=" + phoPvlFileName,
                           "phop=" + paramMapFileName};
  UserInterface options(APP_XML, args);

  try {
    lrowacphomap(options);
  }
  catch(IException &e) {
    FAIL() << "Call to lrowacphomap failed, unable to apply photometric correction to input cube: " 
           << e.what() << std::endl;
  }

  // The FROM band is 415 nm, so the 415 nm Parameters group must be used (#6157)
  double expectedAvg = 165.385496753776;
  double expectedStdDev = 54.612307871522;
  double expectedMedian = 158.830945084295;
  double expectedMin = 59.668346405029;
  double expectedMax = 452.21566772461;
  double expectedSum = 556687.58207321;

  Cube outCube(outCubeFileName);

  std::unique_ptr<Histogram> hist(outCube.histogram());

  EXPECT_NEAR(hist->Average(), expectedAvg, 0.001);
  EXPECT_NEAR(hist->StandardDeviation(), expectedStdDev, 0.001);
  EXPECT_NEAR(hist->Median(), expectedMedian, 0.001);
  EXPECT_NEAR(hist->Minimum(), expectedMin, 0.001);
  EXPECT_NEAR(hist->Maximum(), expectedMax, 0.001);
  EXPECT_NEAR(hist->Sum(), expectedSum, 0.001);
}

TEST(Lrowacphomap, FunctionalTestLrowacphomapNoBack) {
  QTemporaryDir tempDir;
  ASSERT_TRUE(tempDir.isValid());

  QString outCubeFileName = tempDir.path() + "/outTemp.cub";
  QString testCubeFileName = "data/lrowacphomap/M1181493219CE.vis.odd.reduced.cub";
  QString phoPvlFileName = "data/lrowacphomap/hapke_full_reformatted.pvl";
  QString paramMapFileName = "data/lrowacphomap/1x1_70NS_7b_wbhs_albflt_grid_geirist_tcorrect.reduced.cub";

  QVector<QString> args = {"from=" + testCubeFileName + "+1",
                           "to=" + outCubeFileName,
                           "phoa=" + phoPvlFileName,
                           "phop=" + paramMapFileName,
                           "usedem=true"};
  UserInterface options(APP_XML, args);

  try {
    lrowacphomap(options);
  }
  catch(IException &e) {
    FAIL() << "Call to lrowacphomap failed, unable to apply photometric correction to input cube: " 
           << e.what() << std::endl;
  }

  Cube outCube(outCubeFileName);
  std::unique_ptr<Histogram> hist(outCube.histogram());

  // The FROM band is 415 nm, so the 415 nm Parameters group must be used (#6157)
  EXPECT_NEAR(hist->Average(), 164.232563324791, 0.001);
  EXPECT_NEAR(hist->StandardDeviation(), 52.367053956645, 0.001);
  EXPECT_NEAR(hist->Median(), 159.693109445186, 0.001);
  EXPECT_NEAR(hist->Minimum(), 66.110275268555, 0.001);
  EXPECT_NEAR(hist->Maximum(), 439.22891235352, 0.001);
  EXPECT_NEAR(hist->Sum(), 552806.80815125, 0.001);
}

TEST(Lrowacphomap, FunctionalTestLrowacphomapDefaultAlgoAndParCubeWithBack) {
  QTemporaryDir tempDir;
  ASSERT_TRUE(tempDir.isValid());

  QString outCubeFileName = tempDir.path() + "/outTemp.cub";
  QString testCubeFileName = "data/lrowacphomap/M1181493219CE.vis.odd.reduced.cub";
  QString backplaneFileName = "data/lrowacphomap/back.reduced.cub";

  QVector<QString> args = {"from=" + testCubeFileName + "+1",
                           "to=" + outCubeFileName,
                           "backplane=" + backplaneFileName};
  UserInterface options(APP_XML, args);

  try {
    lrowacphomap(options);
  }
  catch(IException &e) {
    FAIL() << "Call to lrowacphomap failed, unable to apply photometric correction to input cube: " 
           << e.what() << std::endl;
  }

  double expectedAvg = 57.150192172911;
  double expectedStdDev = 19.201699528246;
  double expectedMedian = 55.0376024164;
  double expectedMin = 20.151010513306;
  double expectedMax = 157.08757019043;
  double expectedSum = 192367.54685402;

  Cube outCube(outCubeFileName);

  std::unique_ptr<Histogram> hist(outCube.histogram());

  EXPECT_NEAR(hist->Average(), expectedAvg, 0.001);
  EXPECT_NEAR(hist->StandardDeviation(), expectedStdDev, 0.001);
  EXPECT_NEAR(hist->Median(), expectedMedian, 0.001);
  EXPECT_NEAR(hist->Minimum(), expectedMin, 0.001);
  EXPECT_NEAR(hist->Maximum(), expectedMax, 0.001);
  EXPECT_NEAR(hist->Sum(), expectedSum, 0.001);
}

TEST(Lrowacphomap, FunctionalTestLrowacphomapDefaultAlgoAndParCubeNoBack) {
  QTemporaryDir tempDir;
  ASSERT_TRUE(tempDir.isValid());

  QString outCubeFileName = tempDir.path() + "/outTemp.cub";
  QString testCubeFileName = "data/lrowacphomap/M1181493219CE.vis.odd.reduced.cub";

  QVector<QString> args = {"from=" + testCubeFileName + "+1",
                           "to=" + outCubeFileName,
                           "usedem=true"};
  UserInterface options(APP_XML, args);

  try {
    lrowacphomap(options);
  }
  catch(IException &e) {
    FAIL() << "Call to lrowacphomap failed, unable to apply photometric correction to input cube: " 
           << e.what() << std::endl;
  }

  Cube outCube(outCubeFileName);
  std::unique_ptr<Histogram> hist(outCube.histogram());

  EXPECT_NEAR(hist->Average(), 56.750011832815, 0.001);
  EXPECT_NEAR(hist->StandardDeviation(), 18.44290433699, 0.001);
  EXPECT_NEAR(hist->Median(), 55.263128187622, 0.001);
  EXPECT_NEAR(hist->Minimum(), 22.274614334106, 0.001);
  EXPECT_NEAR(hist->Maximum(), 152.65106201172, 0.001);
  EXPECT_NEAR(hist->Sum(), 191020.58597183228, 0.001);
}
