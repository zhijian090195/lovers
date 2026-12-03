"""Convert the baked lm_XX.npy arrays to webp (run with system python3 after Blender)."""
import glob, os, sys, numpy as np
from PIL import Image, ImageFilter
d = sys.argv[1]
for f in sorted(glob.glob(os.path.join(d, "lm_*.npy"))):
    im = Image.fromarray(np.load(f))
    out = f[:-4] + ".webp"; im.save(out, "WEBP", quality=88, method=6); os.remove(f)
    print(out, os.path.getsize(out) // 1024, "KB")
