"""入力の試験で、アプリ側が「受けた時刻」と「その変化を描いた画面を出した時刻」を残すための小さな道具。
使い方: log = InputLog("pygame_ce"); キーやクリックを受けたら log.got("key"|"click", 詳細);
        画面を出した(flip などが戻った)直後に log.presented(); 終わったら log.save()
盤面の上のカーソル(→ キーで右へ)と、クリックで選んだマスも持つ。"""
import json
import os
import time

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(os.path.dirname(HERE), "results")
GW, GH = 40, 30


class InputLog:
    def __init__(self, name, expect=40, timeout=45):
        self.name, self.expect, self.t_end = name, expect, time.time() + timeout
        self.ev, self.pending = [], []
        self.cursor = [0, 15]   # → キーで動くマス
        self.selected = None    # クリックで選んだマス

    def got(self, kind, detail=None):
        r = {"kind": kind, "t_recv": time.perf_counter(), "t_wall": time.time(), "detail": detail}
        self.ev.append(r)
        self.pending.append(r)
        if kind == "key":
            self.cursor[0] = (self.cursor[0] + 1) % GW
        elif kind == "click" and detail:
            self.selected = [int(detail[0]) // 20, int(detail[1]) // 20]

    def presented(self):
        if self.pending:
            t, tw = time.perf_counter(), time.time()
            for r in self.pending:
                r["t_present"], r["t_present_wall"] = t, tw
            self.pending = []

    def done(self):
        return len(self.ev) >= self.expect or time.time() > self.t_end

    def save(self, extra=None):
        out = {"name": self.name, "events": self.ev, **(extra or {})}
        json.dump(out, open(os.path.join(RESULTS, f"input_app_{self.name}.json"), "w", encoding="utf-8"), indent=1)
