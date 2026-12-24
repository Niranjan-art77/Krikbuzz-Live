"""Local integration validation against a running test server only."""
import asyncio,sys
from aiohttp import ClientSession
async def main(h):
 async with ClientSession() as c:
  for route in ['/', '/sw.js','/manifest.webmanifest','/icon.svg','/icon-192.png','/icon-512.png']:
   async with c.get(h+route) as r:
    assert r.status==200,(route,r.status)
    print(route,r.content_type,len(await r.read()))
  a=await (await c.post(h+'/api/auth/login',json={'email':'admin@example.test','password':'temporary-test-password'})).json()
  token=a['token']; hdr={'Authorization':'Bearer '+token}
  start=(await (await c.get(h+'/api/matches')).json())['matches'][0]['seq']
  async with c.ws_connect(h+'/ws?matchId=demo&since='+str(start)) as ws:
   for _ in range(260):
    s=await (await c.post(h+'/api/matches/demo/simulate',headers=hdr,json={})).json()
    if s['end']:break
   assert s['end']
   found=None
   for i in range(300):
    msg=await ws.receive_json(timeout=3)
    if msg['type']=='summary':found=msg;break
   assert found and len(found['highlights'])==3
   data=await (await c.get(h+'/api/matches/demo/summaries')).json()
   assert any(a['round']==found['round'] and a['innings']==found['innings'] for a in data['summaries'])
   print('PASS innings summary WebSocket + REST persistence, score',found['score'],found['wickets'])
if __name__=='__main__':
 asyncio.run(main(sys.argv[1] if len(sys.argv)>1 else 'http://127.0.0.1:8765'))
