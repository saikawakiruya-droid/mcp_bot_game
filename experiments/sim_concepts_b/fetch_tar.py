"""tar.gz の中のテキストのベクトルを、先頭 N 語だけストリームで読む(全体は保存しない)。"""
import sys, tarfile, urllib.request
from pathlib import Path
import numpy as np
name, url, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
resp = urllib.request.urlopen(url)
tf = tarfile.open(fileobj=resp, mode="r|gz")
words, vecs = [], []
for m in tf:
    print("member", m.name, m.size, flush=True)
    if not m.isfile() or not m.name.endswith(".txt"):
        continue
    f = tf.extractfile(m)
    first = True
    for raw in f:
        parts = raw.decode("utf-8", "replace").rstrip().split(" ")
        if first:
            first = False
            if len(parts) == 2:
                continue
        if len(parts) < 10:
            continue
        words.append(parts[0]); vecs.append(np.asarray(parts[1:], dtype=np.float32))
        if len(words) >= N:
            break
    break
resp.close()
np.save(f"vectors/{name}.npy", np.vstack(vecs))
Path(f"vectors/{name}.words.txt").write_text("\n".join(words), encoding="utf-8")
print(name, len(words), len(vecs[0]))
