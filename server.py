import asyncio, hashlib, hmac, json, os, secrets, sqlite3, time
from collections import defaultdict, deque
from pathlib import Path
from aiohttp import web
import ai
import push
from match import deliver,points,next_over,buckets,fixtures,default_fixture,teams
from cluster import RedisBridge

db=sqlite3.connect(os.getenv('DB','match.db'),timeout=5)
redis_url=os.getenv('REDIS_URL','')
simulator=os.getenv('SIMULATOR','1')!='0'
bridge=None
push_queue=None
db.row_factory=sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS users(email TEXT PRIMARY KEY,name,salt,hash,role);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,email,expires);
CREATE TABLE IF NOT EXISTS balls(seq INTEGER PRIMARY KEY,data);
CREATE TABLE IF NOT EXISTS picks(email,r,i,o,bucket,points,PRIMARY KEY(email,r,i,o));
CREATE TABLE IF NOT EXISTS chat(id INTEGER PRIMARY KEY,name,text);
CREATE TABLE IF NOT EXISTS summaries(round INTEGER,innings INTEGER,data TEXT,PRIMARY KEY(round,innings));
CREATE TABLE IF NOT EXISTS fixture_votes(email TEXT,round INTEGER,fixture TEXT,PRIMARY KEY(email,round));
CREATE TABLE IF NOT EXISTS fan_sides(email TEXT,round INTEGER,team TEXT,PRIMARY KEY(email,round));
CREATE TABLE IF NOT EXISTS push_subscriptions(endpoint TEXT PRIMARY KEY,email TEXT NOT NULL,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS chat_rate(email TEXT NOT NULL,ts REAL NOT NULL);
CREATE INDEX IF NOT EXISTS chat_rate_email_ts ON chat_rate(email,ts);
""")
sql=db.execute
row=sql('select data from balls order by seq desc limit 1').fetchone()
state=json.loads(row[0]) if row else None
clients=set()
tasks=set()
limits=defaultdict(deque)
auth_limits=defaultdict(deque)
ask_limits=defaultdict(deque)
routes=web.RouteTableDef()
reply=web.json_response
base='/api/matches/demo'

def digest(password,salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1)

def token_hash(t):
    return hashlib.sha256(t.encode()).hexdigest()

def user(req):
    header=req.headers.get('Authorization','')
    u=sql('select users.* from sessions join users using(email) where token=? and expires>?',
          (token_hash(header[7:]),time.time())).fetchone()
    if not header.startswith('Bearer ') or not u:
        raise web.HTTPUnauthorized(text='Please sign in')
    return u

async def body(req,*keys):
    try:
        data=await req.json()
        values=[data[k] for k in keys]
        if any(not isinstance(v,str) or not v.strip() or len(v)>300 for v in values):
            raise ValueError
        return values
    except (KeyError,TypeError,ValueError):
        raise web.HTTPBadRequest(text='Check the fields')

def throttle(store, identity, count, seconds):
    now=time.monotonic()
    q=store[identity]
    while q and now-q[0]>=seconds:q.popleft()
    if len(q)>=count:
        raise web.HTTPTooManyRequests(text='Too many requests. Try again shortly.')
    q.append(now)
    if len(store)>4096:
        for k,v in list(store.items()):
            if not v or now-v[-1]>=seconds:store.pop(k,None)

@routes.post('/api/auth/{action:signup|login}')
async def auth(req):
    signup=req.match_info['action']=='signup'
    if req.remote:throttle(auth_limits,req.remote,30,60)
    email,password,*rest=await body(req,'email','password',*(['name'] if signup else []))
    email=email.lower().strip()
    if signup:
        if '@' not in email or len(password)<6 or len(rest[0])>40:
            raise web.HTTPBadRequest(text='Use an email, short name and 6+ character password')
        salt=secrets.token_bytes(16)
        hashed=await asyncio.to_thread(digest,password,salt)
        try:
            sql('insert into users values(?,?,?,?,?)',(email,rest[0],salt,hashed,'fan'))
        except sqlite3.IntegrityError:
            raise web.HTTPConflict(text='Email already registered')
    u=sql('select * from users where email=?',(email,)).fetchone()
    if not u or not hmac.compare_digest(u['hash'],await asyncio.to_thread(digest,password,u['salt'])):
        raise web.HTTPUnauthorized(text='Invalid login')
    token=secrets.token_urlsafe(32)
    sql('insert into sessions values(?,?,?)',(token_hash(token),email,time.time()+86400))
    db.commit()
    return reply(dict(token=token,user={k:u[k] for k in ['name','email','role']}))

@routes.post('/api/auth/logout')
async def logout(req):
    user(req)
    with db:sql('delete from sessions where token=?',(token_hash(req.headers['Authorization'][7:]),))
    return reply({'status':'ok'})

def board():
    return [dict(x) for x in sql('select name,coalesce(sum(points),0) points from picks join users using(email) group by email order by points desc,name')]

def refresh_state():
    global state
    if redis_url:
        row=sql('select data from balls order by seq desc limit 1').fetchone()
        if row:state=json.loads(row[0])
    return state

def local_broadcast(data):
    message=json.dumps(data)
    for ws,q in tuple(clients):
        if q.full():
            clients.discard((ws,q))
            asyncio.create_task(ws.close(code=1013))
        else:
            q.put_nowait(message)

def broadcast(data):
    local_broadcast(data)
    if bridge:bridge.send(data)

def bus_gap():
    # Replay from the durable log if an event was lost while Redis was unavailable.
    for ws,q in tuple(clients):
        clients.discard((ws,q))
        asyncio.create_task(ws.close(code=1012))

def receive_remote(data):
    if data.get('type')=='ball':refresh_state()
    local_broadcast(data)

async def cluster_context(app):
    global bridge
    if redis_url:
        bridge=RedisBridge(redis_url,receive_remote,bus_gap)
        await bridge.start()
    yield
    if bridge:await bridge.stop()
    bridge=None

@web.middleware
async def cluster_state(req,handler):
    if redis_url:
        refresh_state()
        if state is None and req.path!='/api/health':
            raise web.HTTPServiceUnavailable(text='Waiting for simulator startup')
    return await handler(req)

async def push_context(app):
    global push_queue
    task=None
    if simulator and push.configured():
        push_queue=asyncio.Queue(8)
        async def worker():
            while True:
                s=await push_queue.get()
                payload=dict(title='WICKET • Krikbuzz Live',body=f"{s['team']} {s['score']}/{s['wickets']} · {s['batter']}",tag=f"krikbuzz-{s['seq']}")
                try:
                    subscriptions=[json.loads(r[0]) for r in sql('select data from push_subscriptions limit 200')]
                    expired=[e for e,status in await push.notify(subscriptions,payload) if status in (404,410)]
                    if expired:
                        with db:db.executemany('delete from push_subscriptions where endpoint=?',[(e,) for e in expired])
                except Exception:
                    print('Web push attempt failed',flush=True)
                finally:push_queue.task_done()
        task=asyncio.create_task(worker())
    yield
    if task:
        task.cancel()
        await asyncio.gather(task,return_exceptions=True)
    push_queue=None

async def enrich(s):
    line,source=await ai.commentary_result(s)
    if line!=s['commentary'] or source!=s.get('commentarySource'):
        s['commentary']=line
        s['commentarySource']=source
        sql('update balls set data=? where seq=?',(json.dumps(s),s['seq']))
        db.commit()
        broadcast(dict(type='commentary',seq=s['seq'],commentary=line,commentarySource=source))

async def enrich_summary(s):
    lines=await ai.innings_summary(s)
    data=dict(type='summary',round=s['round'],innings=s['innings'],team=s['team'],score=s['score'],wickets=s['wickets'],overs=s['overs'],highlights=lines)
    with db:
        sql('insert or replace into summaries values(?,?,?)',(s['round'],s['innings'],json.dumps(data)))
    broadcast(data)

def chosen_fixture(round):
    votes=dict(sql('select fixture,count(*) from fixture_votes where round=? group by fixture',(round,)).fetchall())
    return max(fixtures,key=lambda f:votes.get(f,0)) if votes else default_fixture

def arena_snapshot():
    round=state['round']
    current=state.get('teams',teams)
    votes=dict(sql('select fixture,count(*) from fixture_votes where round=? group by fixture',(round,)).fetchall())
    sides=dict(sql('select team,count(*) from fan_sides where round=? group by team',(round,)).fetchall())
    return dict(type='arena',round=round,locked=state['finished'],
                choices=[dict(id=f,teams=list(pair),votes=votes.get(f,0)) for f,pair in fixtures.items()],
                sides=[dict(team=t,fans=sides.get(t,0)) for t in current],
                leading=chosen_fixture(round))

def tick():
    global state
    sql('BEGIN IMMEDIATE')
    refresh_state()
    new_round=not state or state['finished']
    fixture=chosen_fixture(state['round']) if state and state['finished'] else default_fixture
    s=deliver(state,fixture=fixture if new_round else None)
    s['commentary'],s['commentarySource']=ai.cached_commentary(s)
    s['ts']=int(time.time()*1000)
    settle=s['end'] or (s['legal'] and s['ball']==6)
    with db:
        sql('insert into balls values(?,?)',(s['seq'],json.dumps(s)))
        if settle:
            for b in buckets:
                sql('update picks set points=? where r=? and i=? and o=? and bucket=?',
                    (points(b,s['overRuns']),s['round'],s['innings'],s['over'],b))
    state=s
    broadcast(s)
    if s['wicket'] and push_queue is not None and not push_queue.full():push_queue.put_nowait(s.copy())
    if new_round or s['finished']:
        broadcast(arena_snapshot())
    if s['end']:
        data=dict(type='summary',round=s['round'],innings=s['innings'],team=s['team'],score=s['score'],wickets=s['wickets'],overs=s['overs'],highlights=ai.innings_highlights(s))
        with db:
            sql('insert or replace into summaries values(?,?,?)',(s['round'],s['innings'],json.dumps(data)))
        broadcast(data)
        if ai.key and clients:
            job=asyncio.create_task(enrich_summary(s))
            tasks.add(job)
            job.add_done_callback(tasks.discard)
    if settle:
        broadcast(dict(type='leaderboard',leaderboard=board()))
    if ai.key and (ai._full_mode or (clients and s['commentarySource']=='local')):
        job=asyncio.create_task(enrich(s))
        tasks.add(job)
        job.add_done_callback(tasks.discard)

async def clock(app):
    if simulator and not state:
        tick()
    async def run():
        while True:
            await asyncio.sleep(2.5)
            tick()
    job=asyncio.create_task(run()) if simulator else None
    yield
    if job:job.cancel()
    for task in tuple(tasks):task.cancel()
    await asyncio.gather(*([job] if job else []),*tasks,return_exceptions=True)

def cursor(req):
    try:
        return max(0,int(req.query.get('since','0')))
    except ValueError:
        raise web.HTTPBadRequest()

def history(start,stop):
    return sql('select data from balls where seq>? and seq<=? order by seq',(start,stop))

@routes.get('/ws')
async def socket(req):
    if req.query.get('matchId')!='demo':
        raise web.HTTPNotFound()
    if bridge and not bridge.ready.is_set():raise web.HTTPServiceUnavailable(text='Realtime bridge reconnecting')
    start=cursor(req)
    ws=web.WebSocketResponse(heartbeat=20)
    await ws.prepare(req)
    q=asyncio.Queue(256)
    refresh_state()
    stop=state['seq']
    clients.add((ws,q))
    async def send():
        cursor=start
        while cursor<stop:
            rows=sql('select seq,data from balls where seq>? and seq<=? order by seq limit 128',(cursor,stop)).fetchall()
            if not rows:break
            for row in rows:
                await ws.send_str(row['data'])
                cursor=row['seq']
            await asyncio.sleep(0)
        sent=stop
        while True:
            raw=await q.get()
            message=json.loads(raw)
            if message.get('type')=='ball':
                if message['seq']<=sent:continue
                if message['seq']!=sent+1:
                    await ws.close(code=1012);return
                sent=message['seq']
            await ws.send_str(raw)
    writer=asyncio.create_task(send())
    try:
        async for _ in ws:
            pass
    finally:
        clients.discard((ws,q))
        writer.cancel()
        await asyncio.gather(writer,return_exceptions=True)
    return ws

@routes.get('/api/health')
async def health(req):
    if redis_url and (not state or not bridge or not bridge.ready.is_set()):raise web.HTTPServiceUnavailable(text='Cluster not ready')
    return reply({'status':'ok'})

@routes.get('/api/matches')
async def matches(req):
    return reply(dict(matches=[dict(id='demo',**state)],aiConfigured=bool(ai.key),aiVerified=ai._provider_confirmed,commentaryMode='per-ball' if ai._full_mode else 'budget-aware'))

@routes.get(base+'/balls')
async def balls(req):
    return reply(dict(balls=[json.loads(x[0]) for x in history(cursor(req),state['seq'])]))

@routes.get(base+'/summaries')
async def summaries(req):
    return reply(dict(summaries=[json.loads(row[0]) for row in sql('select data from summaries order by round desc,innings desc limit 4')]))

@routes.get(base+'/leaderboard')
async def leaderboard(req):
    return reply(dict(leaderboard=board()))

@routes.post(base+'/predictions')
async def predict(req):
    u=user(req)
    try:
        p=await req.json()
        i,o,b=p['innings'],p['over'],p['bucket']
        if type(i)!=int or type(o)!=int or b not in buckets:
            raise ValueError
    except (ValueError,TypeError,KeyError):
        raise web.HTTPBadRequest()
    try:
        with db:
            sql('BEGIN IMMEDIATE')
            refresh_state()
            r,inn,over=next_over(state)
            if not 1<=over<=20 or (i,o)!=(inn,over) or p.get('round',r)!=r:
                raise web.HTTPConflict(text='Prediction window closed')
            sql('insert into picks values(?,?,?,?,?,NULL)',(u['email'],r,i,o,b))
    except sqlite3.IntegrityError:
        raise web.HTTPConflict(text='Already predicted')
    broadcast(dict(type='leaderboard',leaderboard=board()))
    return reply(dict(innings=i,over=o,bucket=b,round=r))

@routes.get(base+'/arena')
async def arena(req):
    return reply(arena_snapshot())

@routes.post(base+'/vote')
async def vote(req):
    u=user(req)
    try:
        p=await req.json()
        round,fixture=p['round'],p['fixture']
        if type(round)!=int or fixture not in fixtures:raise ValueError
    except (ValueError,TypeError,KeyError):
        raise web.HTTPBadRequest(text='Choose a valid fixture')
    try:
        with db:
            sql('BEGIN IMMEDIATE');refresh_state()
            if round!=state['round'] or state['finished']:raise web.HTTPConflict(text='Voting has closed for this round')
            sql('insert into fixture_votes values(?,?,?)',(u['email'],round,fixture))
    except sqlite3.IntegrityError:
        raise web.HTTPConflict(text='Your vote is already counted')
    data=arena_snapshot();broadcast(data)
    return reply(data)

@routes.post(base+'/cheer')
async def cheer(req):
    u=user(req)
    try:
        p=await req.json()
        round,team=p['round'],p['team']
        if type(round)!=int or team not in state.get('teams',teams):raise ValueError
    except (ValueError,TypeError,KeyError):
        raise web.HTTPBadRequest(text='Choose a team in this match')
    try:
        with db:
            sql('BEGIN IMMEDIATE');refresh_state()
            if round!=state['round'] or state['finished'] or team not in state.get('teams',teams):raise web.HTTPConflict(text='This match has finished')
            sql('insert into fan_sides values(?,?,?)',(u['email'],round,team))
    except sqlite3.IntegrityError:
        raise web.HTTPConflict(text='You already joined a fan side')
    data=arena_snapshot();broadcast(data)
    return reply(data)

@routes.get(base+'/moments')
async def moments(req):
    rows=sql("select data from balls where json_extract(data,'$.event') in ('4','6','W') order by seq desc limit 16")
    return reply(dict(moments=[json.loads(row[0]) for row in rows]))

@routes.get(base+'/chat')
async def messages(req):
    return reply(dict(chat=[dict(x) for x in sql('select * from chat order by id desc limit 30')][::-1]))

@routes.post(base+'/chat')
async def chat(req):
    u=user(req)
    text,=await body(req,'text')
    now=time.time()
    with db:
        sql('BEGIN IMMEDIATE')
        sql('delete from chat_rate where ts<=?',(now-10,))
        if sql('select count(*) from chat_rate where email=?',(u['email'],)).fetchone()[0]>=5:
            raise web.HTTPTooManyRequests(text='Wait 10 seconds')
        sql('insert into chat_rate values(?,?)',(u['email'],now))
    verdict=await ai.moderate(text)
    if verdict=='unavailable':
        raise web.HTTPServiceUnavailable(text='AI moderation is temporarily busy. Try again shortly.')
    if verdict=='block':
        raise web.HTTPUnprocessableEntity(text='Message blocked by moderation')
    with db:
        mid=sql('insert into chat(name,text) values(?,?)',(u['name'],text)).lastrowid
    msg=dict(type='chat',id=mid,name=u['name'],text=text)
    broadcast(msg)
    return reply(msg)

@routes.post(base+'/ask')
async def ask(req):
    if req.remote:throttle(ask_limits,req.remote,30,60)
    question,=await body(req,'question')
    return reply(dict(answer=await ai.answer(question,state)))

@routes.post(base+'/simulate')
async def simulate(req):
    if user(req)['role']!='admin':
        raise web.HTTPForbidden()
    if not simulator:raise web.HTTPServiceUnavailable(text='Admin simulation must route to leader')
    tick()
    return reply(state)

@routes.get('/api/push/key')
async def push_key(req):
    return reply(dict(enabled=push.configured(),publicKey=push.config()[0] if push.configured() else None))

@routes.post('/api/push/subscribe')
async def subscribe_push(req):
    u=user(req)
    if not push.configured():raise web.HTTPServiceUnavailable(text='Web push is not configured')
    try:sub=push.validate(await req.json())
    except (ValueError,TypeError,KeyError):raise web.HTTPBadRequest(text='Invalid push subscription')
    endpoint=sub['endpoint']
    with db:
        sql('BEGIN IMMEDIATE')
        row=sql('select email from push_subscriptions where endpoint=?',(endpoint,)).fetchone()
        if row and row['email']!=u['email']:raise web.HTTPConflict(text='Subscription belongs to a different account')
        if not row:
            if sql('select count(*) from push_subscriptions where email=?',(u['email'],)).fetchone()[0]>=3 or sql('select count(*) from push_subscriptions').fetchone()[0]>=200:
                raise web.HTTPTooManyRequests(text='Subscription limit reached')
        sql('insert or replace into push_subscriptions values(?,?,?)',(endpoint,u['email'],json.dumps(sub)))
    return reply({'status':'ok'})

@routes.post('/api/push/unsubscribe')
async def unsubscribe_push(req):
    u=user(req)
    try:
        p=await req.json()
        endpoint=p['endpoint']
        if not isinstance(endpoint,str) or len(endpoint)>2048:raise ValueError
    except (ValueError,TypeError,KeyError):raise web.HTTPBadRequest()
    with db:sql('delete from push_subscriptions where endpoint=? and email=?',(endpoint,u['email']))
    return reply({'status':'ok'})

@routes.get('/manifest.webmanifest')
async def manifest(req):
    return web.FileResponse(Path(__file__).with_name('manifest.webmanifest'))

@routes.get('/sw.js')
async def sw(req):
    return web.FileResponse(Path(__file__).with_name('sw.js'),headers={'Cache-Control':'no-cache'})

@routes.get('/icon-{size:192|512}.png')
async def png_icon(req):
    return web.FileResponse(Path(__file__).with_name('icon-'+req.match_info['size']+'.png'))

@routes.get('/icon.svg')
async def icon(req):
    return web.FileResponse(Path(__file__).with_name('icon.svg'))

@routes.get('/')
async def home(req):
    return web.FileResponse(Path(__file__).with_name('index.html'))

app=web.Application(client_max_size=8192,middlewares=[cluster_state])
app.add_routes(routes)
app.cleanup_ctx.append(cluster_context)
app.cleanup_ctx.append(push_context)
app.cleanup_ctx.append(clock)
if __name__=='__main__':
    if os.getenv('ADMIN_EMAIL') and os.getenv('ADMIN_PASSWORD'):
        salt=secrets.token_bytes(16)
        with db:
            sql('insert or ignore into users values(?,?,?,?,?)',(os.environ['ADMIN_EMAIL'].lower(),'Admin',salt,digest(os.environ['ADMIN_PASSWORD'],salt),'admin'))
    web.run_app(app,host='0.0.0.0',port=int(os.getenv('PORT',8080)))
