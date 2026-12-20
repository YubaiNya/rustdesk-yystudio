"""Round-trip the same manifest from the signing job through the server and Linux clients."""
import base64, importlib.util, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, PrivateFormat, NoEncryption
from cryptography.exceptions import InvalidSignature
import channel_sync as sync
import publish

spec=importlib.util.spec_from_file_location('upgrade',Path(__file__).resolve().parents[1]/'linux/upgrade.py')
upgrade=importlib.util.module_from_spec(spec)
spec.loader.exec_module(upgrade)

class ReleaseChecks(unittest.TestCase):
 def test_round_trip(self):
  k=Ed25519PrivateKey.generate()
  profile={**publish.profile,'signing':k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()}
  env={'VERSION':'1.5.5','YY_UPDATE_SEED':base64.b64encode(k.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption())).decode()}
  with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,env), patch.object(publish,'profile',profile), patch.object(publish,'dest',Path(folder)):
   self.assertEqual(sync.YLINK,{(p,a,f) for p in publish.expected for a in publish.expected[p] for f in publish.extensions[p]}|{('source','all','tar.gz')})
   self.assertEqual(len(sync.YLINK),8)
   for platform,arch,fmt in sync.EXPECTED:
    label={'source':'yystudio-source','ios':'ios-aarch64-unsigned','android':'android-'+arch}.get(platform,arch)
    (publish.dest/('rustdesk-1.5.5-'+label+'.'+fmt)).write_bytes(b'sample'*170000)
   publish.manifest()
   body=(publish.dest/sync.NAME).read_bytes()
   signature=(publish.dest/(sync.NAME+'.sig')).read_bytes()
   files=json.loads(body)['artifacts']
   assets=[dict(name=a['file_name'],digest='sha256:'+a['sha256'],state='uploaded',size=a['size'],browser_download_url=a['url']) for a in files]
   assets.extend(dict(name=n,state='uploaded') for n in [sync.NAME,sync.NAME+'.sig','SHA256SUMS'])
   release=dict(tag_name='1.5.5',draft=False,prerelease=False,assets=assets)
   self.assertEqual(sync.validate(profile,body,signature,release),'1.5.5')
   for package in ('deb','rpm','suse.rpm'):
    for cpu in ('x86_64','aarch64'):
     v,f=upgrade.select(body,signature,profile,package,cpu)
     self.assertEqual(v,'1.5.5')
     self.assertEqual(f['sha256'],publish.digest(publish.dest/f['file_name']))
   with self.assertRaises(InvalidSignature):
    upgrade.select(body+b'\n',signature,profile,'deb','x86_64')
 def test_ylink_manifest(self):
  k=Ed25519PrivateKey.generate()
  profile={**publish.profile,'signing':k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()}
  env={'VERSION':'1.5.7','YY_UPDATE_SEED':base64.b64encode(k.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption())).decode()}
  with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,env), patch.object(publish,'profile',profile), patch.object(publish,'dest',Path(folder)):
   for platform,arch,fmt in sync.YLINK:
    label={'source':'yystudio-source','android':'android-'+arch}.get(platform,arch)
    (publish.dest/('rustdesk-1.5.7-'+label+'.'+fmt)).write_bytes(b'sample'*170000)
   publish.manifest()
   body=(publish.dest/sync.NAME).read_bytes()
   sig=(publish.dest/(sync.NAME+'.sig')).read_bytes()
   assets=[dict(name=a['file_name'],digest='sha256:'+a['sha256'],state='uploaded',size=a['size'],browser_download_url=a['url']) for a in json.loads(body)['artifacts']]
   assets.extend(dict(name=n,state='uploaded') for n in [sync.NAME,sync.NAME+'.sig','SHA256SUMS'])
   release=dict(tag_name='1.5.7',draft=False,prerelease=False,assets=assets)
   self.assertEqual(sync.validate(profile,body,sig,release),'1.5.7')
if __name__=='__main__':unittest.main()
