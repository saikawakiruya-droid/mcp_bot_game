import asyncio, json, sys
from mcp import Client
def J(r): return json.loads(r.content[0].text)
async def main():
    async with Client(sys.argv[1]) as c:
        d = J(await c.call_tool("create_match", {})); A={"match_id":d["match_id"],"player_token":d["player_token"]}
        print(J(await c.call_tool("wait_for_round", {**A,"known_round":0}))["status"])
        print(J(await c.call_tool("submit_action", {**A,"action":"pass"}))["accepted"])
        while True:
            s=J(await c.call_tool("wait_for_round", {**A,"known_round":0})); print(s["status"], s["waited_seconds"], s["next_action"])
            if s["status"]!="waiting": break
asyncio.run(main())
