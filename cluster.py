"""Optional Redis pub/sub bridge. SQLite is the durable replay log on one shared host."""
import asyncio,json,secrets

class RedisBridge:
    def __init__(self,url,on_message,on_gap,channel='krikbuzz:demo:events',factory=None):
        self.url,self.on_message,self.on_gap,self.channel=url,on_message,on_gap,channel
        self.origin=secrets.token_hex(8)
        self.queue=asyncio.Queue(2048)
        self.ready=asyncio.Event()
        self.factory=factory
        self.jobs=[]
        self.client=None

    async def start(self):
        if self.factory is None:
            from redis.asyncio import from_url
            self.factory=from_url
        self.client=self.factory(self.url,decode_responses=True)
        self.jobs=[asyncio.create_task(self._subscribe()),asyncio.create_task(self._publish())]
        try:
            await asyncio.wait_for(self.ready.wait(),10)
        except BaseException:
            await self.stop()
            raise

    def send(self,data):
        # Only the remote worker receives its copy; local sockets are notified directly.
        try:self.queue.put_nowait(json.dumps(dict(origin=self.origin,data=data)))
        except asyncio.QueueFull:self.on_gap()

    async def _subscribe(self):
        while True:
            try:
                async with self.client.pubsub() as sub:
                    await sub.subscribe(self.channel)
                    async for message in sub.listen():
                        if message['type']=='subscribe':
                            self.ready.set()
                            continue
                        if message['type']!='message':continue
                        packet=json.loads(message['data'])
                        if packet['origin']!=self.origin:
                            self.on_message(packet['data'])
            except asyncio.CancelledError:raise
            except Exception:
                self.ready.clear()
                self.on_gap()
                print('Redis subscriber reconnecting',flush=True)
                await asyncio.sleep(0.5)

    async def _publish(self):
        while True:
            message=await self.queue.get()
            try:
                await self.ready.wait()
                await self.client.publish(self.channel,message)
            except asyncio.CancelledError:raise
            except Exception:
                self.on_gap()
                # Durable ball history covers missed publications. Never publish stale data after recovery.
                print('Redis publish failed; clients will replay',flush=True)
                await asyncio.sleep(0.5)
            finally:self.queue.task_done()

    async def stop(self):
        for task in self.jobs:task.cancel()
        await asyncio.gather(*self.jobs,return_exceptions=True)
        if self.client is not None:await self.client.aclose()
        self.ready.clear()
