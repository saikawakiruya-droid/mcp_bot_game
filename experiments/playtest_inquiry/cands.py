"""usage: cands.py NAME -> 各手の直前の、両者それぞれの候補の規則の数(公開情報+自分の秘密のカード)と、公開情報だけの候補数"""
import json, sys
import engine as E
rec = json.load(open(f"logs/{sys.argv[1]}.record.json", encoding="utf-8"))
truth = E.T[E.RULE_NAMES.index(rec["secret_rule"])]
priv = {int(s): {E.CARD_ID[c["card"]]: c["fits"] for c in v} for s, v in rec["secret_cards"].items()}
llm = int([k for k, v in rec["players"].items() if v.startswith("llm")][0])
pub = {}
def n(d): return len(E.consistent(d))
for e in rec["events"]:
    if e["type"] in ("query", "guess", "pass", "skipped"):
        who = "LLM" if e["seat"] == llm else "bot"
        c_llm = n({**pub, **priv[llm]}); c_bot = n({**pub, **priv[1-llm]}); c_pub = n(pub)
        desc = e.get("card") or e.get("rule") or ""
        res = (("fits" if e["fits"] else "no") if e["type"] == "query" else
               ("CORRECT" if e.get("correct") else f"wrong ce={e.get('counterexample')} {e.get('counterexample_fits')}") if e["type"] == "guess" else "")
        print(f"m{e['move']:>2} {who:3} {e['type']:6} {desc:45} {res:28} cand(LLM)={c_llm:5} cand(bot)={c_bot:5} public={c_pub}")
        if e["type"] == "query": pub[E.CARD_ID[e["card"]]] = e["fits"]
        if e["type"] == "guess" and not e["correct"]: pub[E.CARD_ID[e["counterexample"]]] = e["counterexample_fits"]
print("final known: LLM", n({**pub, **priv[llm]}), "bot", n({**pub, **priv[1-llm]}))
