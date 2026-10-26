"""案C の語彙表 V を作る。
- ja: fastText cc / wiki の先頭6万語から、janome(IPADIC)で「1語の普通名詞」と判定された語を頻度順に最大2万語
       (固有名詞・数・代名詞・非自立・接尾を除く。1文字の語を除く。かな・漢字のみ)
- en: 先頭6万語から、WordNet に名詞として載る小文字の語(3〜12文字、ストップワードを除く)を最大2万語
両方のベクトルに共通する語だけを使う版(*_common)も作り、ベクトルの違いだけを比べられるようにする。
出力: vocab/<name>.npz(words, readings, vecs 正規化済み float32)
"""
import re
import sys
import unicodedata
from pathlib import Path

import numpy as np

NMAX = 20000
Path("vocab").mkdir(exist_ok=True)


def kata2hira(s):
    return "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in s)


def load(name):
    words = Path(f"vectors/{name}.words.txt").read_text(encoding="utf-8").split("\n")
    V = np.load(f"vectors/{name}.npy")
    return words, V


def ja_filter(words):
    from janome.tokenizer import Tokenizer
    tk = Tokenizer()
    pat = re.compile(r"^[぀-ゟ一-鿿゠-ヿー]{2,8}$")
    keep = {}
    for i, w in enumerate(words):
        w2 = unicodedata.normalize("NFKC", w)
        if w2 != w or not pat.match(w):
            continue
        toks = list(tk.tokenize(w))
        if len(toks) != 1:
            continue
        t = toks[0]
        pos = t.part_of_speech.split(",")
        if pos[0] != "名詞" or pos[1] not in ("一般", "サ変接続", "形容動詞語幹"):
            continue
        rd = t.reading if t.reading != "*" else w
        keep[w] = (i, kata2hira(rd))
    return keep


def en_filter(words):
    from nltk.corpus import wordnet as wn
    import nltk
    nltk.data.path.insert(0, "nltk_data")
    stop = set("the and for that with you was are this have from not your but can will has all they his her she him its our their what which who when where how why been were had would could should there here than then them these those some any more most such only also very just into over after before about other each many much own same both".split())
    keep = {}
    for i, w in enumerate(words):
        if not re.match(r"^[a-z]{3,12}$", w) or w in stop:
            continue
        syn = wn.synsets(w, pos=wn.NOUN)
        if not syn:
            continue
        # 名詞として最初に出る語(=名詞が主な用法)に絞る
        alls = wn.synsets(w)
        if alls[0].pos() != "n":
            continue
        keep[w] = (i, w)
    return keep


def save(name, wl, readings, V):
    Vn = V / np.linalg.norm(V, axis=1, keepdims=True)
    np.savez(f"vocab/{name}.npz", words=np.array(wl), readings=np.array(readings), vecs=Vn.astype(np.float32))
    print(name, len(wl))


if __name__ == "__main__":
    lang = sys.argv[1]
    if lang == "ja":
        a, b = "ja_cc", (sys.argv[2] if len(sys.argv) > 2 else "ja_wiki")
        filt = ja_filter
    else:
        a, b = "en_cc", "en_glove50"
        filt = en_filter
    data = {}
    for n in (a, b):
        words, V = load(n)
        keep = filt(words)
        data[n] = (words, V, keep)
    common = [w for w in data[a][2] if w in data[b][2]]
    common.sort(key=lambda w: data[a][2][w][0])
    common = common[:NMAX]
    for n in (a, b):
        words, V, keep = data[n]
        own = sorted(keep, key=lambda w: keep[w][0])[:NMAX]
        save(n, own, [keep[w][1] for w in own], V[[keep[w][0] for w in own]])
        save(n + ("_common" if b in ("ja_wiki", "en_glove50") else "_c2"), common, [keep[w][1] for w in common], V[[keep[w][0] for w in common]])
