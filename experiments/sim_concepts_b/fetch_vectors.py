"""単語ベクトルの先頭 N 語だけをストリームで取り出す(全体はダウンロードしない)。
出力: vectors/<name>.words.txt と vectors/<name>.npy(float32)
使い方: python fetch_vectors.py <name> <url> <N> [gz|txt]
"""
import gzip
import sys
import urllib.request
from pathlib import Path

import numpy as np

name, url, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
kind = sys.argv[4] if len(sys.argv) > 4 else ("gz" if url.endswith(".gz") else "txt")
Path("vectors").mkdir(exist_ok=True)
resp = urllib.request.urlopen(url)
stream = gzip.GzipFile(fileobj=resp) if kind == "gz" else resp
words, vecs = [], []
first = True
nbytes = 0
for raw in stream:
    nbytes += len(raw)
    line = raw.decode("utf-8", errors="replace").rstrip("\n").rstrip()
    parts = line.split(" ")
    if first:
        first = False
        if len(parts) == 2:  # fastText のヘッダ行 "語数 次元"
            continue
    if len(parts) < 10:
        continue
    words.append(parts[0])
    vecs.append(np.asarray(parts[1:], dtype=np.float32))
    if len(words) >= N:
        break
resp.close()
V = np.vstack(vecs)
np.save(f"vectors/{name}.npy", V)
Path(f"vectors/{name}.words.txt").write_text("\n".join(words), encoding="utf-8")
print(name, V.shape, "decompressed bytes read", nbytes)
