import asyncio, json, sys, random
from mcp import Client
def J(r): return json.loads(r.content[0].text)
async def main():
    url = sys.argv[1]
    rng = random.Random(3)
    async with Client(url) as c:
        tools = await c.list_tools(); print([t.name for t in tools.tools])
        d = J(await c.call_tool("create_match", {})); mid, tok = d["match_id"], d["player_token"]
        A = {"match_id": mid, "player_token": tok}
        s = d["state"]; print(s["next_action"])
        # illegal: protected cell, bad mirror, flip empty
        for bad in ({"action":"place","cell":"A2","mirror":"slash"},{"action":"place","cell":"E4","mirror":"x"},{"action":"flip","cell":"E4"}):
            print("illegal ->", J(await c.call_tool("submit_action", {**A, **bad}))["error"])
        known = 0
        while not s["finished"]:
            # pick best of a few previews
            best=None
            for cell in rng.sample([f"{c}{r}" for c in "CDEFG" for r in "123456789"], 6):
                for mir in ("slash","backslash"):
                    p = J(await c.call_tool("preview", {**A, "action":"place","cell":cell,"mirror":mir}))
                    if p["ok"] and (best is None or p["points_this_round"]["red"]>best[0]): best=(p["points_this_round"]["red"],cell,mir)
            r = J(await c.call_tool("submit_action", {**A, "action":"place","cell":best[1],"mirror":best[2]}))
            print("submit", best, r["accepted"], r["next_action"])
            r2 = J(await c.call_tool("submit_action", {**A, "action":"pass"})); print(" double ->", r2.get("error"))
            while True:
                s = J(await c.call_tool("wait_for_round", {**A, "known_round": known}))
                print(" wait", s["status"], s["waited_seconds"], s["last_resolved_round"], s["next_action"])
                if s["status"] != "waiting": break
            known = s["last_resolved_round"]
            print(" last", s["last_round"]["red"], s["last_round"]["blue"], s["last_round"]["gained"], s["score"])
        print("final", s["score"], s.get("winner")); print("\n".join(s["light"])); print(s["mirrors"], s["locked_cells"])
asyncio.run(main())
