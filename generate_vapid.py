"""Generate application-server VAPID keys once. Keep the generated file private."""
import base64,os
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
def encode(raw):return base64.urlsafe_b64encode(raw).decode().rstrip('=')
key=ec.generate_private_key(ec.SECP256R1())
public=encode(key.public_key().public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint))
private=encode(key.private_bytes(serialization.Encoding.DER,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
path=Path('.env.push')
with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w') as f:
    f.write('VAPID_PUBLIC_KEY='+public+'\nVAPID_PRIVATE_KEY='+private+'\nVAPID_SUBJECT=mailto:YOUR_CONTACT_EMAIL\n')
print('Private .env.push generated. Edit contact email, transfer as private service environment secrets; never commit.')
