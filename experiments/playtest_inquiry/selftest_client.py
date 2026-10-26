"""MCP 経由で1局を自己テストする(候補を数えて当てる簡単なクライアント)。"""
import asyncio, json, sys, time
from mcp import Client
import engine as E

WRONG_FIRST = len(sys.argv) > 2
async def main():
    url = sys.argv[1]
    async with Client(url) as c:
        async def call(name, **kw):
            t = time.monotonic()
            r = await c.call_tool(name, kw)
            d = json.loads(r.content[0].text)
            print(f"[{time.monotonic()-t:5.1f}s] {name} {kw.get('card') or kw.get('rule') or ''} -> {d.get('result')} status={d.get('status')}")
            for e in d.get("new_events", []): print("    ", e)
            return d
        d = json.loads((await c.call_tool("create_match", {})).content[0].text)
        mid, tok = d["match_id"], d["player_token"]; st = d["state"]
        print("you_move_first", d["you_move_first"], st["next_action"])
        a = dict(match_id=mid, player_token=tok)
        await call("guess_rule", **a, rule="color=purple")      # 文法の誤り(手番は消費しない)
        await call("query_card", **a, card="10-red-circle")     # 不正なカード
        while True:
            if st["status"] in ("opponent_turn", "waiting_for_opponent_final"):
                st = await call("wait_for_turn", **a); continue
            if st["status"] == "finished":
                print("RESULT", st["result"]); break
            known = {E.CARD_ID[x["card"]]: x["fits"] for x in st["public_cards"] + st["your_secret_cards"]}
            C = E.consistent(known)
            if st["status"] == "final_answer_needed":
                st = await call("submit_final_answer", **a, rule=E.RULE_NAMES[C[0]]); continue
            if WRONG_FIRST and st["move_number"] < 3:
                st = await call("guess_rule", **a, rule="color=red", comment="deliberate wrong guess"); continue
            if len(C) <= 2 or st["your_queries_left"] == 0:
                st = await call("guess_rule", **a, rule=E.RULE_NAMES[C[0]], comment="selftest")
            else:
                pubs = set(known)
                cards = [i for i in range(108) if i not in pubs]
                cnt = E.T[C][:, cards].sum(axis=0); best = cards[int(abs(cnt - len(C)/2).argmin())]
                st = await call("query_card", **a, card=E.CARD_NAMES[best], comment=f"{len(C)} candidates")
asyncio.run(main())
