"""Opt-in Web Push. Provider credentials are optional, private server configuration."""
import asyncio,base64,json,os,re
from urllib.parse import urlsplit

def config():
    return os.getenv('VAPID_PUBLIC_KEY',''),os.getenv('VAPID_PRIVATE_KEY',''),os.getenv('VAPID_SUBJECT','')

def configured():
    return all(config())

def decode_key(value,size):
    if not isinstance(value,str) or not re.fullmatch(r'[a-zA-Z0-9_-]+={0,2}',value) or len(value)>200:
        raise ValueError('Invalid subscription key')
    raw=base64.urlsafe_b64decode(value+'='*(-len(value)%4))
    if len(raw)!=size:raise ValueError('Invalid subscription key length')
    return value

def validate(sub):
    endpoint=sub['endpoint']
    if not isinstance(endpoint,str) or len(endpoint)>2048:raise ValueError('Bad endpoint')
    u=urlsplit(endpoint)
    allowed={'fcm.googleapis.com','updates.push.services.mozilla.com','web.push.apple.com','notify.windows.com','wns2-bl2p.notify.windows.com'}
    if u.scheme!='https' or not u.hostname or u.username or u.password or u.fragment or u.port not in (None,443):
        raise ValueError('Invalid push URL')
    if u.hostname not in allowed and not u.hostname.endswith('.notify.windows.com'):
        raise ValueError('Only trusted browser push endpoints are supported')
    if not u.path or u.path=='/':raise ValueError('Missing endpoint path')
    keys=sub['keys']
    return dict(endpoint=endpoint,keys=dict(p256dh=decode_key(keys['p256dh'],65),auth=decode_key(keys['auth'],16)))

def transmit(sub,payload):
    from pywebpush import webpush,WebPushException
    _,secret,subject=config()
    try:
        webpush(subscription_info=sub,data=json.dumps(payload),vapid_private_key=secret,
                vapid_claims={'sub':subject},ttl=90,timeout=5)
        return 200
    except WebPushException as e:
        return e.response.status_code if e.response is not None else 0
    except Exception:
        return 0

async def notify(subscriptions,payload,send=transmit):
    semaphore=asyncio.Semaphore(8)
    async def one(sub):
        async with semaphore:
            status=await asyncio.to_thread(send,sub,payload)
            return sub['endpoint'],status
    return await asyncio.gather(*(one(sub) for sub in subscriptions))
