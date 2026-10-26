# Panda3D を直接使う試作(ursina の venv で動かす)。 python bench.py [window|offscreen]
# 全ユニットを 1 つの Geom(四角 N 個の三角形)にまとめ、毎フレーム頂点の配列を書き換える。
import array
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "common"))
mode = sys.argv[1] if len(sys.argv) > 1 else "window"
from common import *
from panda3d.core import (Filename, GeomVertexArrayFormat, InternalName, GeomEnums, Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat,
                          LineSegs, TextNode, loadPrcFileData)

loadPrcFileData("", f"win-size {W} {H}\nsync-video false\nwindow-title panda3d")
if mode == "offscreen":
    loadPrcFileData("", "window-type offscreen")
from direct.showbase.ShowBase import ShowBase

base = ShowBase()
base.setBackgroundColor(*(c / 255 for c in BG), 1)  # a=1 にしないと画面写真の背景が透明になる
root = base.render2d.attachNewNode("px")  # 画素座標にする: x 0..W, y 0..H(下向き)
root.setScale(2 / W, 1, -2 / H)
root.setPos(-1, 0, 1)
ls = LineSegs()
ls.setColor(*(c / 255 for c in GRID), 1)
for gx in range(0, W, CELL):
    ls.moveTo(gx, 0, 0); ls.drawTo(gx, 0, H)
for gy in range(0, H, CELL):
    ls.moveTo(0, 0, gy); ls.drawTo(W, 0, gy)
root.attachNewNode(ls.create())
tn = TextNode("hud")
hud_np = base.aspect2d.attachNewNode(tn)
hud_np.setScale(0.05)
hud_np.setPos(-base.getAspectRatio() + 0.02, 0, 0.93)
FC = [[c / 255 for c in col] + [1.0] for col in COLORS]
state = {}


def ensure(n):
    if state.get("n") == n:
        return
    if "np" in state:
        state["np"].removeNode()
    af = GeomVertexArrayFormat()  # 位置 3 個 + 色 4 個、どちらも float32(配列をそのまま書けるように)
    af.addColumn(InternalName.getVertex(), 3, GeomEnums.NTFloat32, GeomEnums.CPoint)
    af.addColumn(InternalName.getColor(), 4, GeomEnums.NTFloat32, GeomEnums.CColor)
    vd = GeomVertexData("u", GeomVertexFormat.registerFormat(af), Geom.UHDynamic)
    vd.setNumRows(4 * n)
    tri = GeomTriangles(Geom.UHStatic)
    for i in range(n):
        k = 4 * i
        tri.addVertices(k, k + 1, k + 2)
        tri.addVertices(k, k + 2, k + 3)
    g = Geom(vd)
    g.addPrimitive(tri)
    gn = GeomNode("units")
    gn.addGeom(g)
    state.update(n=n, vd=vd, np=root.attachNewNode(gn), buf=array.array("f", bytes(4 * n * 7 * 4)))


def draw(units, hud):
    buf = state["buf"]
    j = 0
    for x, y, t in units:
        c = FC[t]
        x2, y2 = x + UNIT, y + UNIT
        buf[j:j + 28] = array.array("f", (x, 0, y, *c, x2, 0, y, *c, x2, 0, y2, *c, x, 0, y2, *c))
        j += 28
    state["vd"].modifyArray(0).modifyHandle().copyDataFrom(buf)
    tn.setText(hud)
    base.taskMgr.step()


rows = []
for n in NS:
    ensure(n)
    w = World(n)
    b = Bench("panda3d_batch", n, mode)
    while not b.frame(w.step, lambda: draw(zip(w.x, w.y, w.team), w.hud())):
        pass
    rows.append(b.summary())
    if n == 1000:
        base.win.saveScreenshot(Filename.fromOsSpecific(os.path.join(RESULTS, f"shot_panda3d_{mode}.png")))
save(f"panda3d_{mode}", rows, {"pipe": base.pipe.getInterfaceName()})
sys.stdout.flush()
os._exit(0)
