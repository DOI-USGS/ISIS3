#include <memory>
#include <sstream>
#include <vector>

#include <QString>

#include "Brick.h"
#include "Cube.h"
#include "FileName.h"
#include "HapkeLROC.h"
#include "IException.h"
#include "Pvl.h"
#include "PvlGroup.h"
#include "PvlKeyword.h"
#include "PvlObject.h"
#include "SpecialPixel.h"
#include "TempFixtures.h"

#include "gtest/gtest.h"

using namespace Isis;

namespace {
  // Hapke parameters (w, b, c, Bco, hc, Bso, hs, theta, phi) for three filters
  // at the two pixels of the parameter map.
  const int FILTERS[3] = {415, 566, 689};
  const double PARAMETERS[3][2][9] = {
    {{0.20, 0.25, 0.50, 0.80, 0.05, 1.50, 0.08, 20.0, 0.30},    // 415 nm, sample 1
     {0.25, 0.27, 0.40, 0.70, 0.06, 1.40, 0.09, 18.0, 0.32}},   // 415 nm, sample 2
    {{0.30, 0.22, 0.45, 0.60, 0.06, 1.30, 0.07, 22.0, 0.35},    // 566 nm, sample 1
     {0.35, 0.24, 0.35, 0.55, 0.07, 1.20, 0.08, 19.0, 0.33}},   // 566 nm, sample 2
    {{0.40, 0.20, 0.40, 0.50, 0.07, 1.10, 0.06, 24.0, 0.40},    // 689 nm, sample 1
     {0.45, 0.21, 0.30, 0.45, 0.08, 1.00, 0.07, 21.0, 0.38}}};  // 689 nm, sample 2

  // The parameter map covers the Moon with two 180x180 degree pixels:
  // longitude 45 is in sample 1 and longitude 225 is in sample 2. Sample 2,
  // line 1 is the bottom-right (last) pixel of the map, which the parameter
  // brick cache used to index one element past the end of its array.
  const double LON_SAMPLE_1 = 45.0;
  const double LON_SAMPLE_2 = 225.0;

  // Expected values, independently computed in double precision from the
  // Hapke (2012) equations (with Hapke (1984) macroscopic roughness). The
  // reference angles are Incref = 60, Emiref = 0, Pharef = 60, and the test
  // angles are A = (i 45, e 10, g 50) and B = (i 30, e 20, g 15).
  const double RAW_415_S1_A = 0.04930138145067909;
  const double RAW_415_S1_B = 0.10128860213048284;
  const double RAW_415_S1_REF = 0.032758225327743799;
  const double RAW_415_S2_A = 0.063646079080402942;
  const double RAW_415_S2_REF = 0.042595800305196448;
  const double RAW_566_S1_A = 0.075756873732992988;
  const double RAW_689_S1_A = 0.10549020741058042;
  const double NORM_415_S1_A = 0.66444842647086877;
  const double NORM_415_S2_A = 0.66926039939374649;
  const double NORM_566_S1_A = 0.67631027095889218;
  const double NORM_566_S2_A = 0.68460357738024835;
  const double NORM_689_S1_A = 0.68368923999341269;
  // 415 nm sample 1 parameters with w and b exchanged (w = 0.25, b = 0.20)
  const double RAW_SWAPPED_S1_REF = 0.04172225571211035;
  const double NORM_SWAPPED_S1_A = 0.68402141943440953;

  const double TOLERANCE = 1e-10;
}

class HapkeLROCParameters : public TempTestingFiles {
  protected:
    std::unique_ptr<Cube> paramMap;
    std::unique_ptr<Cube> inputCube;

    void SetUp() override {
      TempTestingFiles::SetUp();
      createParameterMap();
    }

    void TearDown() override {
      if (paramMap) {
        paramMap->close();
      }
      if (inputCube) {
        inputCube->close();
      }
    }

    // Write a parameter map with 9 bands per filter. If nullBand is not 0, that
    // parameter map band is set to Null at sample 2. If swapped566 is true, the
    // 566 nm bands hold the 415 nm values in the same band order but the first two
    // bands are named b, w, so the value vector is identical while w and b differ.
    void createParameterMap(int nullBand = 0, bool swapped566 = false) {
      QString path = tempDir.path() + "/parameterMap.cub";
      if (paramMap) {
        paramMap->close();
      }
      // Double pixels, so the parameters are stored exactly as written
      Cube cube;
      cube.setDimensions(2, 1, 27);
      cube.setPixelType(Double);
      cube.create(path);

      const char *names[9] = {"w", "b", "c", "Bco", "hc", "Bso", "hs", "theta", "phi"};
      PvlKeyword name("Name");
      for (int f = 0; f < 3; f++) {
        for (int p = 0; p < 9; p++) {
          if (swapped566 && f == 1 && p < 2) {
            name += names[1 - p];
          }
          else {
            name += names[p];
          }
        }
      }
      PvlGroup bandBin("BandBin");
      bandBin += name;
      cube.putGroup(bandBin);

      PvlGroup mapping("Mapping");
      mapping += PvlKeyword("ProjectionName", "Equirectangular");
      mapping += PvlKeyword("CenterLongitude", "0.0");
      mapping += PvlKeyword("TargetName", "Moon");
      mapping += PvlKeyword("EquatorialRadius", "1737400.0", "meters");
      mapping += PvlKeyword("PolarRadius", "1737400.0", "meters");
      mapping += PvlKeyword("LatitudeType", "Planetocentric");
      mapping += PvlKeyword("LongitudeDirection", "PositiveEast");
      mapping += PvlKeyword("LongitudeDomain", "360");
      mapping += PvlKeyword("MinimumLatitude", "-90.0");
      mapping += PvlKeyword("MaximumLatitude", "90.0");
      mapping += PvlKeyword("MinimumLongitude", "0.0");
      mapping += PvlKeyword("MaximumLongitude", "360.0");
      mapping += PvlKeyword("UpperLeftCornerX", "0.0", "meters");
      mapping += PvlKeyword("UpperLeftCornerY", "2729101.5381734534", "meters");
      mapping += PvlKeyword("PixelResolution", "5458203.076346907", "meters/pixel");
      mapping += PvlKeyword("Scale", "0.005555555555555556", "pixels/degree");
      mapping += PvlKeyword("CenterLatitude", "0.0");
      cube.putGroup(mapping);

      Brick brick(1, 1, 27, cube.pixelType());
      for (int sample = 1; sample <= 2; sample++) {
        for (int f = 0; f < 3; f++) {
          for (int p = 0; p < 9; p++) {
            int source = (swapped566 && f == 1) ? 0 : f;
            brick[9 * f + p] = PARAMETERS[source][sample - 1][p];
          }
        }
        if (sample == 2 && nullBand > 0) {
          brick[nullBand - 1] = Isis::Null;
        }
        brick.SetBasePosition(sample, 1, 1);
        cube.write(brick);
      }
      cube.close();

      paramMap.reset(new Cube(path));
    }

    // Write a 1x1 input cube whose BandBin/Center lists the given filters
    void createInputCube(std::vector<QString> centers) {
      QString path = tempDir.path() + "/input.cub";
      Cube cube;
      cube.setDimensions(1, 1, (int) centers.size());
      cube.create(path);

      PvlKeyword center("Center");
      for (const QString &c : centers) {
        center += c;
      }
      PvlGroup bandBin("BandBin");
      bandBin += center;
      cube.putGroup(bandBin);
      cube.close();

      inputCube.reset(new Cube(path));
    }

    // Photometric model PVL with one Parameters group per listed filter, in the given order
    Pvl photometricModel(std::vector<int> groupFilters) {
      std::ostringstream os;
      os << "Object = PhotometricModel\n"
            "  Units  = Degrees\n"
            "  Incref = 60.0\n"
            "  Emiref = 0.0\n"
            "  Pharef = 60.0\n"
            "  Hfunc  = HG\n"
            "  Group = Algorithm\n"
            "    Name = HapkeLROC\n"
            "  EndGroup\n";
      for (int filter : groupFilters) {
        int f = 0;
        while (FILTERS[f] != filter) {
          f++;
        }
        os << "  Group = Parameters\n"
              "    BandBinCenter = " << filter << "\n"
              "    Bands = (";
        for (int p = 0; p < 9; p++) {
          os << (p ? ", " : "") << 9 * f + p + 1;
        }
        os << ")\n  EndGroup\n";
      }
      os << "EndObject\n";

      Pvl pvl;
      std::istringstream is(os.str());
      is >> pvl;
      return pvl;
    }
};


TEST_F(HapkeLROCParameters, SingleBandIgnoresOtherFilterGroups) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({415, 566, 689});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
  pho.setNormalized(false);
  EXPECT_NEAR(pho.photometry(30, 20, 15, 0, LON_SAMPLE_1, 1), RAW_415_S1_B, TOLERANCE);
}


TEST_F(HapkeLROCParameters, SingleBandReorderedGroups) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({689, 415, 566});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, SingleBandOnlyMatchingGroup) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({415});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
  pho.setNormalized(false);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), RAW_415_S1_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, MultiBandRepeatedBandSwitching) {
  createInputCube({"415", "566", "689"});
  Pvl pvl = photometricModel({415, 566, 689});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  const double raw[3] = {RAW_415_S1_A, RAW_566_S1_A, RAW_689_S1_A};
  const double norm[3] = {NORM_415_S1_A, NORM_566_S1_A, NORM_689_S1_A};
  const int bands[7] = {1, 2, 3, 1, 3, 2, 1};

  // Same location and angles every call, only the band changes
  pho.setNormalized(false);
  for (int band : bands) {
    EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, band), raw[band - 1], TOLERANCE)
        << "Raw photometry for band " << band;
  }
  pho.setNormalized(true);
  for (int band : bands) {
    EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, band), norm[band - 1], TOLERANCE)
        << "Normalized photometry for band " << band;
  }
}


TEST_F(HapkeLROCParameters, MultiBandDifferentLocations) {
  createInputCube({"415", "566"});
  Pvl pvl = photometricModel({566, 415});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 2), NORM_566_S2_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1), NORM_415_S2_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 2), NORM_566_S1_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, SameAnglesDifferentLocations) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({415});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  // Angles equal to the reference angles, then a second set of angles
  pho.setNormalized(false);
  EXPECT_NEAR(pho.photometry(60, 0, 60, 0, LON_SAMPLE_1, 1), RAW_415_S1_REF, TOLERANCE);
  EXPECT_NEAR(pho.photometry(60, 0, 60, 0, LON_SAMPLE_2, 1), RAW_415_S2_REF, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1), RAW_415_S2_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), RAW_415_S1_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, NormalizationAtNewLocationAfterReferenceAngles) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({415});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(60, 0, 60, 0, LON_SAMPLE_1, 1), 1.0, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1), NORM_415_S2_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, SpecialParameterValue) {
  // 415 nm hs (parameter map band 7) is Null at sample 2
  createParameterMap(7);
  createInputCube({"415", "566"});
  Pvl pvl = photometricModel({415, 566});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_TRUE(IsNullPixel(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1)));
  EXPECT_TRUE(IsNullPixel(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1)));
  pho.setNormalized(false);
  EXPECT_TRUE(IsNullPixel(pho.photometry(30, 20, 15, 0, LON_SAMPLE_2, 1)));

  // Other bands at that location, and the same band elsewhere, are unaffected
  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 2), NORM_566_S2_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
  EXPECT_TRUE(IsNullPixel(pho.photometry(45, 10, 50, 0, LON_SAMPLE_2, 1)));
}


TEST_F(HapkeLROCParameters, MissingParametersForBand) {
  createInputCube({"415", "600"});
  Pvl pvl = photometricModel({415, 566, 689});

  try {
    HapkeLROC pho(pvl, *inputCube, false, paramMap.get());
    FAIL() << "Expected an exception for a band without a Parameters group";
  }
  catch (IException &e) {
    EXPECT_TRUE(e.toString().contains("No Parameters group in the photometric model has a "
                                      "BandBinCenter matching band [2]"))
        << e.toString().toStdString();
  }
}


TEST_F(HapkeLROCParameters, DuplicateParametersForBand) {
  createInputCube({"415"});
  Pvl pvl = photometricModel({415, 566, 415});

  try {
    HapkeLROC pho(pvl, *inputCube, false, paramMap.get());
    FAIL() << "Expected an exception for two Parameters groups matching one band";
  }
  catch (IException &e) {
    EXPECT_TRUE(e.toString().contains("Multiple Parameters groups in the photometric model "
                                      "match band [1]"))
        << e.toString().toStdString();
  }
}


TEST_F(HapkeLROCParameters, NumericWavelengthMatch) {
  // 415.0 in the cube matches BandBinCenter = 415 in the PVL
  createInputCube({"415.0"});
  Pvl pvl = photometricModel({566, 415, 689});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
}


TEST_F(HapkeLROCParameters, IdenticalValuesDifferentParameterNames) {
  // Both groups read the same nine numbers, but in the 566 nm group they mean
  // different parameters, so the cached reflectance of one must not be reused
  createParameterMap(0, true);
  createInputCube({"415", "566"});
  Pvl pvl = photometricModel({415, 566});
  HapkeLROC pho(pvl, *inputCube, false, paramMap.get());

  pho.setNormalized(false);
  EXPECT_NEAR(pho.photometry(60, 0, 60, 0, LON_SAMPLE_1, 1), RAW_415_S1_REF, TOLERANCE);
  EXPECT_NEAR(pho.photometry(60, 0, 60, 0, LON_SAMPLE_1, 2), RAW_SWAPPED_S1_REF, TOLERANCE);
  pho.setNormalized(true);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 1), NORM_415_S1_A, TOLERANCE);
  EXPECT_NEAR(pho.photometry(45, 10, 50, 0, LON_SAMPLE_1, 2), NORM_SWAPPED_S1_A, TOLERANCE);
}
