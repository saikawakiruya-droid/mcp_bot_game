import asyncio, json, sys, random
from mcp import Client
def J(r): return json.loads(r.content[0].text)
async def main():
    url = sys.argv[1]; rng = random.Random(3)
    async with Client(url) as c:
        tools = await c.list_tools(); print("tools:", [t.name for t in tools.tools])
        d = J(await c.call_tool("join_match", {})); mid, tok = d["match_id"], d["player_token"]
        A = {"match_id": mid, "player_token": tok}
        print("join next:", d["next_action"], "rings:", d["board"]["rings"])
        print("illegal:", J(await c.call_tool("submit_action", {**A, "ring": 4, "step": 3}))["error"])
        print("preview:", J(await c.call_tool("preview", {**A, "my_ring": 0, "my_step": 1, "their_ring": 0, "their_step": -1}))["round_points"])
        n_wait = 0
        while True:
            st = J(await c.call_tool("get_state", A))
            if st["finished"]: break
            if rng.random() < 0.3: await asyncio.sleep(7)   # let the bot move first sometimes
            r = J(await c.call_tool("submit_action", {**A, "ring": rng.randrange(4), "step": rng.choice([-2,-1,1,2])}))
            print("submit r", r["submitted_for_round"], "last_resolved", r["last_resolved_round"], "next:", r["next_action"])
            while r["next_action"].startswith("wait_for_round"):
                r = J(await c.call_tool("wait_for_round", A)); n_wait += 1
                print("  wait", r["wait_status"], r["waited_seconds"], "last_resolved", r["last_resolved_round"], "next:", r["next_action"])
        print("final:", st["totals"], st["result"], "waits:", n_wait)
asyncio.run(main())
