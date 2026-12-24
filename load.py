"""Usage: python load.py [https://your-host]"""
import asyncio,time,sys
from aiohttp import ClientSession

async def main(host):
    async with ClientSession() as c:
        start=(await (await c.get(host+'/api/matches')).json())['matches'][0]['seq']
        async def connect(seq):
            return await c.ws_connect(host+'/ws?matchId=demo&since='+str(seq))
        async def read(ws,seq):
            while True:
                m=await ws.receive_json(timeout=6)
                if m['type']=='ball':
                    assert m['seq']==seq
                    return time.time()*1000-m['ts']
        fans=await asyncio.gather(*(connect(start) for _ in range(50)))
        for n in range(1,5):
            delays=await asyncio.gather(*(read(w,start+n) for w in fans))
            print(len(fans),'fans, seq',start+n,'max ms',round(max(delays),2))
            if n>1:
                assert max(delays)<1000
        await asyncio.gather(*(w.close() for w in fans))
        async with await connect(start+1) as ws:
            for n in range(2,6):
                await read(ws,start+n)
        print('Replay and transition to live passed')

asyncio.run(main(sys.argv[1].rstrip('/') if len(sys.argv)>1 else 'http://localhost:8080'))
