"""usage: analyze.py NAME  -> 集計(標準出力)と logs/NAME.summary.json"""
import json, sys, collections
import numpy as np
import engine as E
name = sys.argv[1]
rec = json.load(open(f"logs/{name}.record.json", encoding="utf-8"))
llm = int([k for k, v in rec["players"].items() if v.startswith("llm")][0])
# --- claude stream-json
tools = collections.Counter(); texts = []; result = None; model = None; tool_err = 0
for line in open(f"logs/{name}.claude.jsonl", encoding="utf-8"):
    try: d = json.loads(line)
    except Exception: continue
    if d.get("type") == "system" and d.get("subtype") == "init": model = d.get("model")
    if d.get("type") == "assistant":
        for c in d["message"]["content"]:
            if c["type"] == "tool_use":
                tools[c["name"].split("__")[-1]] += 1
                texts.append(("TOOL", c["name"].split("__")[-1] + " " + json.dumps(c["input"], ensure_ascii=False)[:300]))
            elif c["type"] == "text": texts.append(("TEXT", c["text"]))
            elif c["type"] == "thinking": texts.append(("THINK", c.get("thinking", "")[:3000]))
    if d.get("type") == "user":
        for c in d["message"]["content"] if isinstance(d["message"]["content"], list) else []:
            if c.get("type") == "tool_result" and c.get("is_error"): tool_err += 1; texts.append(("TOOLERR", str(c.get("content"))[:300]))
    if d.get("type") == "result": result = d
# --- server tool log
srv = [json.loads(l) for l in open(f"logs/{name}.server.jsonl", encoding="utf-8")]
waits = [s for s in srv if s["kind"] == "tool" and s["name"] == "wait_for_turn"]
# --- LLM の1手あたりの時間: 手番が回ってきた時刻(直前の相手の手・休み・開始)から、LLM の手までの時間
ev = rec["events"]
think = []; last_turn_start = None
for e in ev:
    if e["type"] in ("query", "guess", "pass", "forced_pass", "skipped", "final_phase") or e["id"] == 0:
        if e.get("seat") == llm and e["type"] in ("query", "guess", "pass", "forced_pass"):
            if last_turn_start is not None: think.append(round(e["t"] - last_turn_start, 1))
            last_turn_start = None
        else:
            last_turn_start = e["t"]
illegal = [e for e in ev if e["type"] == "illegal" and e.get("seat") == llm]
llm_moves = [e for e in ev if e.get("seat") == llm and e["type"] in ("query", "guess", "pass")]
guesses = [e for e in ev if e.get("seat") == llm and e["type"] == "guess"]
# 推理の時点の候補数(LLM が知っていた情報で)
truth = E.T[E.RULE_NAMES.index(rec["secret_rule"])]
priv = [E.CARD_ID[c["card"]] for c in rec["secret_cards"][str(llm)]]
known = {p: bool(truth[p]) for p in priv}
cand_at = []
for e in ev:
    if e["type"] == "guess" and e["seat"] == llm:
        C = E.consistent(known); cand_at.append({"move": e["move"], "rule": e["rule"], "correct": e["correct"], "n_candidates_before": int(len(C)),
              "contradicted_known": e.get("contradicted_known", [])})
    if e["type"] == "query": known[E.CARD_ID[e["card"]]] = e["fits"]
    if e["type"] == "guess" and not e["correct"]: known[E.CARD_ID[e["counterexample"]]] = e["counterexample_fits"]
q_own_secret = [e["card"] for e in ev if e["type"] == "query" and e["seat"] == llm and e.get("own_secret")]
summ = {"name": name, "model": model, "llm_seat": llm, "llm_first": llm == 0, "secret_rule": rec["secret_rule"],
        "phase": rec["phase"], "winner": ("llm" if rec["winner"] == llm else "draw" if rec["winner"] == "draw" else "bot" if rec["winner"] is not None else None),
        "end_reason": rec["end_reason"], "moves_total": rec["moves"], "llm_moves": len(llm_moves),
        "llm_queries": sum(e["type"] == "query" for e in llm_moves), "llm_guesses": len(guesses),
        "illegal": [e["reason"] for e in illegal], "queried_own_secret": q_own_secret,
        "think_s_per_move": think, "think_mean": round(float(np.mean(think)), 1) if think else None,
        "tool_calls": dict(tools), "tool_calls_total": sum(tools.values()), "tool_result_errors": tool_err,
        "wait_calls": len(waits), "wait_waited": [w["waited"] for w in waits],
        "guesses": cand_at, "final_answers": rec["final_answers"],
        "duration_s": result and round(result.get("duration_ms", 0) / 1000, 1), "num_turns": result and result.get("num_turns"),
        "cost_usd": result and result.get("total_cost_usd"), "is_error": result and result.get("is_error"),
        "final_text": result and result.get("result")}
json.dump(summ, open(f"logs/{name}.summary.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(summ, ensure_ascii=False, indent=1))
with open(f"logs/{name}.transcript.txt", "w", encoding="utf-8") as f:
    for k, t in texts: f.write(f"--- {k}\n{t}\n")
