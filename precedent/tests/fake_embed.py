"""Stand-in embedder for offline tests: hashed bag of words. Not semantic; tests plumbing only."""
import re
import zlib

import numpy as np

STOP = set("the a an of and or to in on for is are was were be by with as at from this that it its".split())


def fake_embed(texts):
    out = []
    for t in texts:
        v = np.zeros(512, dtype=np.float32)
        for w in re.findall(r"[a-z0-9]+", t.lower().replace("search_document", "").replace("search_query", "")):
            if w not in STOP:
                v[zlib.crc32(w.encode()) % 512] += 1.0
        out.append(v.tolist())
    return out
