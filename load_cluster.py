"""Run against two real server instances, each sharing the same Redis bus and DB."""
import asyncio,sys,time
from aiohttp import ClientSession
async def main(a,b):
    async with ClientSession() as c:
        seqs=[]
        for host in (a,b):
            async with c.get(host+'/api/matches') as r:seqs.append((await r.json())['matches'][0]['seq'])
        start=max(seqs)
        async def connect(host,seq):return await c.ws_connect(host+'/ws?matchId=demo&since='+str(seq))
        clients=await asyncio.gather(*(connect(a if i%2 else b,start) for i in range(50)))
        async def next_ball(ws,seq):
            while True:
                m=await ws.receive_json(timeout=8)
                if m.get('type')=='ball':
                    assert m['seq']==seq,(m['seq'],seq)
                    return time.time()*1000-m['ts']
        try:
            for n in range(1,5):
                values=await asyncio.gather(*(next_ball(w,start+n) for w in clients))
                print('25 + 25 clients; seq',start+n,'max ms',round(max(values),2))
                if n>1:assert max(values)<1000
        finally:await asyncio.gather(*(w.close() for w in clients))
        async with await connect(b,start+1) as ws:
            for n in range(2,6):await next_ball(ws,start+n)
        print('Cross-instance ordered replay and live transition passed.')
if __name__=='__main__':asyncio.run(main(*(sys.argv[1:3] or ['http://127.0.0.1:8081','http://127.0.0.1:8082'])))
