import asyncio, json, sys
from mcp import Client
async def main():
    url = sys.argv[1]
    async def prog(p, t, m): print("PROGRESS", p, t, m, flush=True)
    async with Client(url) as c:
        r = await c.call_tool("create_match", {})
        d = json.loads(r.content[0].text); print(d)
        mid, tok = d["match_id"], d["player_token"]
        for i in range(5):
            r = await c.call_tool("submit_move", {"match_id": mid, "player_token": tok, "move": "rock"}); print(r.content[0].text)
            while True:
                r = await c.call_tool("wait_for_turn", {"match_id": mid, "player_token": tok}, progress_callback=prog)
                w = json.loads(r.content[0].text); print(w["status"], w["waited_seconds"])
                if w["status"] != "waiting": break
        print(w["score"])
asyncio.run(main())
