#!/usr/bin/env python3
"""Join the per-job trace files of one run: merge_npz.py <out.npz> <traces per job> <mask_seeds.vh> <job.npz>...
Stops, and keeps the job files, if a job is short or any two traces used the same masks."""
import os
import sys

import numpy as np

import check_masks

PER_TRACE = ("P_reg", "P_comb", "P_tot", "P_func", "P_glitch", "T_tot", "T_func", "E_fine", "P_block",
             "P_block_func", "P_switch", "P_internal", "labels", "secret_id", "secret_val", "context_id",
             "context_val")


def main(out, nper, vh, files):
    ds = [np.load(f, allow_pickle=False) for f in files]
    keys = ds[0].files
    for f, d in zip(files, ds):
        if d.files != keys or int(d["capture_cycles"]) != int(ds[0]["capture_cycles"]):
            sys.exit("  [FAIL] merge: %s was made with other settings" % f)
        if "block_names" in keys and list(d["block_names"]) != list(ds[0]["block_names"]):
            sys.exit("  [FAIL] merge: %s has different blocks" % f)
        lab = d["labels"]
        if len(lab) != nper or int((lab == 0).sum()) * 2 != nper:
            sys.exit("  [FAIL] merge: %s has %d traces (%d fixed), expected %d" % (f, len(lab), (lab == 0).sum(), nper))
    names = check_masks.word_names(vh)
    if names:
        check_masks.check([f[:-4] + ".masks.csv" for f in files], names, nper)
    # one key at a time, so the memory need stays that of the largest array
    tmp = out[:-4] + ".part.npz"
    import zipfile
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as z:
        for k in keys:
            v = np.concatenate([d[k] for d in ds], axis=0) if k in PER_TRACE else ds[0][k]
            with z.open(k + ".npy", "w", force_zip64=True) as fh:
                np.lib.format.write_array(fh, v, allow_pickle=False)
    os.replace(tmp, out)
    n = len(files) * nper
    print("[merge] %d jobs -> %s : %d traces (fixed %d, random %d)" % (len(files), out, n, n // 2, n // 2))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4:])
