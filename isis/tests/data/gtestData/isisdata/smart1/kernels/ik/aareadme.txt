=============================================================================
SMART-1 IK Files
=============================================================================

  Last Update: 22 DEC 2005

  This "aareadme.txt" file describes the contents of the KERNELS/IK directory
  of the SMART-1 SPICE data server. It also provides the file naming
  conventions used for the SMART-1 IK kernels, and it provides identification
  of the most current version of each kind of IK file.

  All these IK files are produced manually with the information supplied by
  SMART-1 teams describing the science instruments.

  All IK files (*.TI) contained in this directory are UNIX text
  files. These may be used in a non-compatible text environment by using the
  ASCII mode of FTP to port the files. [Ref 1a]

  Contact Jorge Diaz del Rio (jdiaz@rssd.esa.int) or Joe Zender 
  (Joe.Zender@esa.int) if you have any questions.

=============================================================================
References
=============================================================================

  1. Selected SPICE Tutorials from the NAIF server:
ftp://naif.jpl.nasa.gov/pub/naif/toolkit_docs/Tutorials/office/individual_docs
       
       a) Porting Kernels Tutorial     09_porting_kernels.ppt
       b) IK Tutorial                  17_ik.ppt

  2. NAIF IDs Required Reading. NAIF Document No. 219.12  30 Jul 2003

=============================================================================
SMART-1 IK Directory Structure
=============================================================================
  aareadme.txt       Text file describing the directory structure, the naming
                     conventions for the IK, and the current version(s) of
                     each IK type.

  former_versions    Subdirectory that contains obsolete versions of the IK
                     files that have been updated in the Current IK Kernel
                     Set.

=============================================================================
SMART-1 Instrument Kernel Naming Convention	        SMART1_instr_Vxx.TI
=============================================================================

      token             description
      ---------         -----------------------------------------------------
      xx                Version Number.
      instr             Acronym of the instrument:
                            AMIE
                            DCIXS
                            SIR
                            SPEDE
                            XSM

=============================================================================
Current IK Kernels Set
=============================================================================

  Name                    Comments
  -------------------     ---------------------------------------------------
  SMART1_AMIE_Vxx.TI      AMIE Instrument Kernel, containing AMIE camera and
                          filters optics, detector, and field-of-view
                          parameters.

  SMART1_DCIXS_Vxx.TI     D-CIXS Instrument Kernel, containing D-CIXS 
                          spectrometer optics, detector and field-of-view
                          parameters.

  SMART1_SIR_Vxx.TI       SIR Instrument Kernel, containing SIR spectrometer
                          optics, detector, and field-of-view parameters.

  SMART1_SPEDE_Vxx.TI     SPEDE Instrument Kernel, containing SPEDE geometry
                          parameters and IK code examples in C and FORTRAN.

  SMART1_XSM_Vxx.TI       XSM Instrument Kernel, containing XSM spectrometer
                          detector, optics, spectral and field-of-view
                          parameters.

