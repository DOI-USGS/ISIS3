#include "BulletDskShape.h"
#include "IException.h"
#include "SpecialPixel.h"
#include "TestUtilities.h"


#include <gtest/gtest.h>

using namespace Isis;

TEST(BulletDskShapeTests, DefaultConstructor) {
  BulletDskShape defaultDskShape;
  EXPECT_EQ(defaultDskShape.name(), "");
  EXPECT_FALSE((bool) defaultDskShape.body());
  EXPECT_EQ(defaultDskShape.getNumTriangles(), 0);
  EXPECT_EQ(defaultDskShape.getNumVertices(), 0);
}

TEST(BulletDskShapeTests, SingleSegment) {
  QString dskfile("$ISISTESTDATA/isis/src/base/unitTestData/hay_a_amica_5_itokawashape_v1_0_64q.bds");

  BulletDskShape itokawaShape(dskfile);
  // The gtest data tree holds a 1154-vertex resampling of the Itokawa model
  // (same descriptor); the full model has 25350 vertices and 49152 plates.
  EXPECT_PRED_FORMAT2( AssertQStringsEqual, itokawaShape.name(), dskfile);
  EXPECT_DOUBLE_EQ(itokawaShape.maximumDistance(), 0.67822089061336455);
  EXPECT_TRUE((bool) itokawaShape.body());
  EXPECT_EQ(itokawaShape.getNumTriangles(), 2304);
  EXPECT_EQ(itokawaShape.getNumVertices(), 1154);

  btMatrix3x3 truthTriangle(0, 0, -0.092852846087266405,
                            -0.092852846087266405, 0.0113536013734305, 0,
                            0, -0.092852846087266405, 0.0113536013734305);
  btMatrix3x3 triangle = itokawaShape.getTriangle(0);
  EXPECT_TRUE(triangle == truthTriangle);

  btVector3 truthNormal(0.0098047694915156646,
                        0.009675865227368902,
                        0.0086216510265055835);
  btVector3 normal = itokawaShape.getNormal(0);
  
  EXPECT_NEAR(normal.x(), truthNormal.x(), 1e-10);
  EXPECT_NEAR(normal.y(), truthNormal.y(), 1e-10);
  EXPECT_NEAR(normal.z(), truthNormal.z(), 1e-10);
}

TEST(BulletDskShapeTests, BadFile) {
  EXPECT_THROW(BulletDskShape("not_a_file"), IException);
}


TEST(BulletDskShapeTests, MutiSegment) {
  QString dskfile("$ISISTESTDATA/isis/src/base/unitTestData/test_shape.bds");

  BulletDskShape multiseg(dskfile);
  EXPECT_PRED_FORMAT2( AssertQStringsEqual, multiseg.name(), dskfile);
  EXPECT_DOUBLE_EQ(multiseg.maximumDistance(), 7.3484692283495345);
  EXPECT_TRUE((bool) multiseg.body());
  EXPECT_EQ(multiseg.getNumTriangles(), 28);
  EXPECT_EQ(multiseg.getNumVertices(), 26);

  btMatrix3x3 truthTriangle(0, 0, 6,
                            0, 6, 1,
                            0, 5, 2);
  btMatrix3x3 triangle = multiseg.getTriangle(0);
  EXPECT_TRUE(triangle == truthTriangle);


  btVector3 truthNormal(1, 0, 0);
  btVector3 normal = multiseg.getNormal(0);

  EXPECT_NEAR(normal.x(), truthNormal.x(), 1e-10);
  EXPECT_NEAR(normal.y(), truthNormal.y(), 1e-10);
  EXPECT_NEAR(normal.z(), truthNormal.z(), 1e-10);
}
