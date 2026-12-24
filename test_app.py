import unittest,os,time,asyncio
from unittest.mock import patch
os.environ['DB']=':memory:'
os.environ.pop('LLM_KEY',None)
from aiohttp.test_utils import AioHTTPTestCase
from server import app,base,sql,db
from match import deliver,points

class Cricket(unittest.TestCase):
    def test_score(self):
        s=deliver(None,'Wd')
        self.assertEqual((s['score'],s['overs']),(1,'0.0'))
        for e in ['Nb','1','W','4','0','6','2']:
            s=deliver(s,e)
        self.assertEqual((s['score'],s['wickets'],s['overs'],s['runRate']),(15,1,'1.0',15))
        for _ in range(9):
            s=deliver(s,'W')
        s=deliver(s,'6')
        self.assertEqual(s['target'],16)
        s=deliver(deliver(s,'6'),'6')
        self.assertTrue(s['finished'])
        self.assertEqual(deliver(s,'1')['round'],2)

    def test_points(self):
        self.assertEqual([points('0-5',x) for x in (5,6,10,11)],[10,3,3,0])

class Contract(AioHTTPTestCase):
    async def get_application(self):
        # Deterministic deliveries keep the prediction-scoring test reproducible.
        patcher=patch("match.random.choice",return_value="1")
        patcher.start()
        self.addCleanup(patcher.stop)
        return app

    async def test_contract(self):
        c=self.client
        self.assertEqual(await (await c.get('/api/health')).json(),{'status':'ok'})
        data=dict(email='fan@example.org',name='Fan',password='testpass',role='admin')
        u=await (await c.post('/api/auth/signup',json=data)).json()
        self.assertEqual(u['user']['role'],'fan')
        h={'Authorization':'Bearer '+(await (await c.post('/api/auth/login',json=data)).json())['token']}
        async def post(path,p,status):
            res=await c.post(base+'/'+path,json=p,headers=h)
            self.assertEqual(res.status,status)
            return res
        await post('simulate',{},403)
        # Subscription endpoints are auth protected and validate trusted HTTPS push services.
        import base64
        enc=lambda n:base64.urlsafe_b64encode(bytes([4])*n).decode().rstrip('=')
        sub={'endpoint':'https://fcm.googleapis.com/fcm/send/test','keys':{'p256dh':enc(65),'auth':enc(16)}}
        with patch('push.config',return_value=('public-test','private-test','mailto:test@example.org')):
            self.assertEqual((await (await c.get('/api/push/key')).json())['enabled'],True)
            self.assertEqual((await c.post('/api/push/subscribe',json=sub)).status,401)
            self.assertEqual((await c.post('/api/push/subscribe',json=sub,headers=h)).status,200)
            self.assertEqual((await c.post('/api/push/subscribe',json=dict(sub,endpoint='https://127.0.0.1/x'),headers=h)).status,400)
            self.assertEqual((await c.post('/api/push/unsubscribe',json={'endpoint':sub['endpoint']},headers=h)).status,200)
        arena=(await (await c.get(base+'/arena')).json())
        rnd=arena['round']
        await post('vote',dict(round=rnd,fixture='ind-eng'),200)
        await post('vote',dict(round=rnd,fixture='ind-nz'),409)
        await post('cheer',dict(round=rnd,team='India'),200)
        await post('cheer',dict(round=rnd,team='Australia'),409)
        arena=(await (await c.get(base+'/arena')).json())
        self.assertEqual(arena['leading'],'ind-eng')
        self.assertEqual(arena['sides'][0]['fans'],1)
        p=dict(innings=1,over=2,bucket='6-10')
        await post('predictions',p,200)
        await post('predictions',p,409)
        await post('predictions',dict(p,over=1),409)
        await post('chat',dict(text='idiot'),422)
        for _ in range(4):
            await post('chat',dict(text='nice'),200)
        await post('chat',dict(text='nice'),429)
        self.assertIn("can't",(await (await post('ask',dict(question='Weather?'),200)).json())['answer'])
        self.assertIn("runs",(await (await post('ask',dict(question='Who is the top scorer?'),200)).json())['answer'])
        sql("update users set role='admin'")
        db.commit()
        for _ in range(14):
            await post('simulate',{},200)
        rows=(await (await c.get(base+'/balls?since=1')).json())['balls']
        self.assertEqual([r['seq'] for r in rows],list(range(2,rows[-1]['seq']+1)))
        runs=sum(r['runs'] for r in rows if r['over']==2)
        board=(await (await c.get(base+'/leaderboard')).json())['leaderboard']
        self.assertEqual(board[0]['points'],points('6-10',runs))
        # Reconnecting receives all missed deliveries before newly simulated balls.
        end=rows[-1]['seq']
        async with await c.ws_connect('/ws?matchId=demo&since='+str(end-4)) as ws:
            for seq in range(end-3,end+1):
                message=await ws.receive_json(timeout=2)
                self.assertEqual((message['type'],message['seq']),('ball',seq))
            await post('simulate',{},200)
            self.assertEqual((await ws.receive_json(timeout=2))['seq'],end+1)
        # End both innings using deterministic wickets, then start the voted fixture.
        with patch("match.random.choice",return_value="W"):
            for _ in range(22):
                match=await (await post('simulate',{},200)).json()
                if match['round']>rnd:break
        self.assertEqual(match['teams'],['India','England'])
        self.assertEqual(match['round'],rnd+1)
        self.assertEqual((await (await c.get(base+'/arena')).json())['sides'][0]['fans'],0)
        self.assertTrue((await (await c.get(base+'/moments')).json())['moments'])
        await post('vote',dict(round=rnd,fixture='ind-eng'),409)
        res=await c.post('/api/auth/logout',json={},headers=h)
        self.assertEqual(res.status,200)
        await post('simulate',{},401)

if __name__=='__main__':
    unittest.main()
