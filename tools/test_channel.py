import base64, os, hashlib, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat
from cryptography.exceptions import InvalidSignature
import channel_sync as c

def case():
 key=Ed25519PrivateKey.generate()
 profile={'repository':c.REPO,'signing':key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw).hex()}
 files=[]
 for i,(platform,arch,fmt) in enumerate(sorted(c.EXPECTED)):
  name='rustdesk-1.5.5-'+platform+'-'+arch+'.'+fmt
  files.append(dict(platform=platform,arch=arch,format=fmt,file_name=name,url=c.ORIGIN+'download/1.5.5/'+name,
                    sha256=hashlib.sha256(name.encode()).hexdigest(),size=24516673+i*204800))
 doc=dict(app='rustdesk',package_id='rustdesk',version='1.5.5',release_id='1.5.5',signature_key_id=c.KEY_ID,schema_version=1,artifacts=files)
 sign=lambda data:json.dumps(dict(key_id=c.KEY_ID,schema_version=1,algorithm='ed25519',signature=base64.b64encode(key.sign(c.CONTEXT+data)).decode())).encode()
 assets=[dict(name=a['file_name'],digest='sha256:'+a['sha256'],state='uploaded',size=a['size'],browser_download_url=a['url']) for a in files]
 assets.extend(dict(name=n,state='uploaded') for n in [c.NAME,c.NAME+'.sig','SHA256SUMS'])
 release=dict(tag_name='1.5.5',draft=False,prerelease=False,assets=assets)
 return doc,profile,sign,release

class Channel(unittest.TestCase):
 def setUp(self):
  self.doc,self.profile,self.sign,self.rel=case()
  self.msg=json.dumps(self.doc).encode()
  self.sig=self.sign(self.msg)
 def test_valid(self):
  self.assertEqual(c.validate(self.profile,self.msg,self.sig,self.rel),'1.5.5')
 def test_invalid_signature(self):
  with self.assertRaises(InvalidSignature):c.validate(self.profile,self.msg+b' ',self.sig,self.rel)
 def test_incomplete(self):
  self.rel['assets'].pop(0)
  with self.assertRaises(ValueError):c.validate(self.profile,self.msg,self.sig,self.rel)
 def test_mismatched_hash(self):
  self.rel['assets'][2]['digest']='sha256:'+'1'*64
  with self.assertRaises(ValueError):c.validate(self.profile,self.msg,self.sig,self.rel)
 def test_signed_wrong_host(self):
  self.doc['artifacts'][0]['url']='https://example.org/wrong.exe'
  b=json.dumps(self.doc).encode()
  with self.assertRaises(ValueError):c.validate(self.profile,b,self.sign(b),self.rel)
 @unittest.skipUnless(os.name=='posix','Production symlink tests run on Linux')
 def test_activation_and_rollback(self):
  with tempfile.TemporaryDirectory() as d:
   dst=Path(d).resolve()
   with patch.object(c,'get',side_effect=[json.dumps(self.rel).encode(),self.msg,self.sig]):
    c.sync(self.profile,dst)
   live=dst/'current'
   self.assertEqual(json.loads((live/'update.json').read_text())['url'],c.ORIGIN+'tag/1.5.5')
   self.rel['tag_name']='1.5.4'
   with patch.object(c,'get',return_value=json.dumps(self.rel).encode()),self.assertRaises(ValueError):c.sync(self.profile,dst)
   self.assertEqual((live/c.NAME).read_bytes(),self.msg)
 def inline_metadata(self):
  self.rel['body']='Release notes\n<!-- yystudio-manifest-v1 '+base64.b64encode(self.msg).decode()+' '+base64.b64encode(self.sig).decode()+' -->\n'
  for f in self.rel['assets']:
   if f['name'] in (c.NAME,c.NAME+'.sig'):
    b=self.msg if f['name']==c.NAME else self.sig
    f.update(size=len(b),digest='sha256:'+hashlib.sha256(b).hexdigest())
 @unittest.skipUnless(os.name=='posix','Production symlink tests run on Linux')
 def test_cdn_unreachable(self):
  self.inline_metadata()
  with tempfile.TemporaryDirectory() as d,patch.object(c,'get',side_effect=[json.dumps(self.rel).encode(),RuntimeError('offline')]):
   c.sync(self.profile,d)
   self.assertEqual((Path(d)/'current'/c.NAME).read_bytes(),self.msg)
 def test_wrong_asset_digest(self):
  self.inline_metadata()
  next(a for a in self.rel['assets'] if a['name']==c.NAME)['digest']='sha256:'+'f'*64
  with tempfile.TemporaryDirectory() as d,patch.object(c,'get',side_effect=[json.dumps(self.rel).encode(),RuntimeError('offline')]),self.assertRaises(ValueError):
   c.sync(self.profile,d)
  self.assertFalse((Path(d)/'current').exists())
 def test_inline_bad_signature(self):
  self.sig=self.sign(self.msg+b' ')
  self.inline_metadata()
  with tempfile.TemporaryDirectory() as d,patch.object(c,'get',side_effect=[json.dumps(self.rel).encode(),RuntimeError('offline')]),self.assertRaises(InvalidSignature):
   c.sync(self.profile,d)
  self.assertFalse((Path(d)/'current').exists())
 def test_pending(self):
  with tempfile.TemporaryDirectory() as d,patch.object(c,'get',return_value=None):
   c.sync(self.profile,d)
   self.assertFalse((Path(d)/'current').exists())
if __name__=='__main__':unittest.main()
