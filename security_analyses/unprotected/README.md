# Side-channel assessment: unprotected baseline

```text
Side-channel leakage assessment -- unprotected baseline

Run every target from this directory (security_analyses/unprotected).

Layout this Makefile expects:
  ../../source/*.sv        RTL
  ./sca_capture.vh         shared capture header (this directory)
  ./qif_schedule.vh        QIF enumeration header (this directory)
  ./tb/*.sv                testbenches
  ./scripts/*.py           analysis
  ./build ./traces ./out   generated

FIRST ORDER TVLA          make null DUT=pe   then   make tvla DUT=pe
ADLA                      make adla DUT=pe          (reuses the dataset)
SECOND ORDER TVLA         make tvla2 DUT=pe         (reuses the dataset)
QIF                       make qif QDUT=pe          (needs its own capture)
QIF, 5x5 CENTRE PE        make qif_centre SECRET=wt (sampled; wt | act | psum)
SPECIFIC INFORMATION (SI) make si  QDUT=mult SECRET=wt   (reuses qif's capture,
                                                           outputs go to
                                                           out/specific_inf_outputs)

Everything at once, one DUT:   make allorders DUT=pe
Everything, every DUT:         make all

Knobs
  N=2000        traces (split 50/50)
  SEED=1
  TARGET=act    act | wt | both | row0  -- which operand carries the contrast
  ROWS= COLS=   systolic array geometry (DUT=array)
  ACT_MODE=1    0=PASS 1=RELU 2=RELU_CLIP 3=LEAKY_RELU (DUT=act)
  WIN_LEN=8     pooling window (DUT=maxpool)
  PERM=500      label permutations for the ADLA threshold
  REPEATS=20    subsets per point in a TTD sweep

QIF knobs
  SECRET=wt     wt | act | mode | m0 | len   -- which secret category
  QIF_CTX=256   enumerated contexts (array, mac ACC_STEPS=2)
  ACC_STEPS=1   MAC: 1 = exhaustive single step, 2 = accumulate on context
  ACC_STEP=1    requantize/psum sweep stride; 1 = true exhaustive
  RESUME= QLIMIT=   checkpoint a long enumeration into chunks

Centre-PE QIF knobs (5x5 array, sampled, equal-frequency binning)
  SECRET=wt     wt | act | psum -- which centre-PE input is the raw
                secret (psum = partial sum ENTERING the centre PE); the
                other inputs and all other PEs are random plaintext
  QBINS=32      equal-frequency bins B (32 or 64)
  QTPB=100      target traces per bin per secret class (rule: 100-200)
  QN=           traces for wt/act; default 256 x QBINS x QTPB (819,200 at B=32)
  QREP=16       psum only: traces per secret value. psum walks all 61,406
                reachable values, so N = 61,406 x QREP (982,496 at 16)
  QCAP=8        capture window, cycles from the first activation injection

SI (Specific Information) knobs
  SI_SNRS=      space-separated SNRs, e.g. SI_SNRS="100 10 1 0.1" --
                per-secret SI under Gaussian noise, by quadrature (no
                sampling). Omit for the noiseless SI report only.
```
