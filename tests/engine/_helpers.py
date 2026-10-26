"""テストの共通部品: エンジンと、照合の基準(試算のコピー)を読み込む。

エンジンの場所は環境変数 PRISM_GARDEN_SRC で変えられる(既定はリポジトリの src/)。
"""
import os
import sys

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.environ.get("PRISM_GARDEN_SRC") or os.path.normpath(os.path.join(HERE, "..", "..", "src"))
REF = os.path.join(HERE, "reference")

if SRC not in sys.path:
    sys.path.insert(0, SRC)
if REF not in sys.path:
    sys.path.insert(0, REF)

import prism_garden  # noqa: E402,F401
import prism as sim_prism  # noqa: E402  試算 experiments/sim_concepts_a/prism.py のコピー
import common as sim_common  # noqa: E402  試算 experiments/sim_concepts_a/common.py のコピー


def sim_game():
    """試算の asymlock 版(初版のルールの基準)。"""
    return sim_prism.Prism(**sim_prism.VARIANTS["asymlock"])
