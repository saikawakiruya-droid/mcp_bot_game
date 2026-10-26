import json,sys
for f in sys.argv[1:]:
    print("=====",f)
    hidinfo={}
    for line in open(f,encoding="utf-8"):
        r=json.loads(line); k=r["kind"]
        if k=="http_in":
            b=r["body"]; m=b.get("method") if isinstance(b,dict) else None
            p=(b.get("params") or {}) if isinstance(b,dict) else {}
            meta=p.get("_meta")
            extra=""
            if m=="initialize": extra=f" proto={p.get('protocolVersion')} client={p.get('clientInfo')} caps={p.get('capabilities')}"
            if m=="tools/call": extra=f" tool={p.get('name')} meta={meta}"
            print(f"{r['t']:8} IN  hid={r['hid']} {r['method']} {m} id={b.get('id') if isinstance(b,dict) else ''} hdr={r['headers']}{extra}" if r['hid']<=3 or m=="initialize" else f"{r['t']:8} IN  hid={r['hid']} {r['method']} {m} id={b.get('id') if isinstance(b,dict) else ''} proto_hdr={r['headers'].get('mcp-protocol-version')} origin={r['headers'].get('origin')}{extra}")
        elif k in("http_resp_start","http_resp_end","http_client_disconnect","http_exc"):
            print(f"{r['t']:8}     hid={r['hid']} {k} {r.get('status','')} after={r.get('after')} {r.get('ctype','')}{r.get('err','')}")
        elif k in ("wait_start","wait_end","wait_cancelled","bot_round_open","round_resolved","server_start"):
            print(f"{r['t']:8} -- {k} {{{', '.join(f'{a}={v}' for a,v in r.items() if a not in('t','wall','kind'))}}}")
