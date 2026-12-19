#!/usr/bin/python3
"""Optional updater for a user-enrolled Linux installation. Default is check-only."""
import argparse, base64, hashlib, json, os, platform, re, shutil, subprocess, tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SITE='https://desk.yystudio.com.cn/download/'
PROFILE=Path(__file__).resolve().parent/'profile.json'
OWNER='YubaiNya/rustdesk-yystudio'
ID='yystudio-ed25519-01'

def check(condition,reason):
 if not condition:raise ValueError(reason)

def command(*args):
 return subprocess.check_output(args,timeout=90,text=True).strip()

def download(url,dst,limit):
 subprocess.run(['curl','-q','-fsSL','--proto','=https','--proto-redir','=https','--max-redirs','5',
                 '--max-filesize',str(limit),'--retry','2','--connect-timeout','12','--max-time','450',
                 '--output',str(dst),url],check=True,timeout=1450)
 check(0<dst.stat().st_size<=limit,'invalid download length')

def version(v):
 check(re.fullmatch(r'(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})\.(0|[1-9][0-9]{0,4})',v),'unexpected version')
 return tuple(map(int,v.split('.')))

def select(raw,signature,profile,fmt,arch):
 env=json.loads(signature)
 check(env['algorithm']=='ed25519' and env['key_id']==ID and env['schema_version']==1,'signature')
 Ed25519PublicKey.from_public_bytes(bytes.fromhex(profile['signing'])).verify(
     base64.b64decode(env['signature'],validate=True),b'RustDesk update metadata v1\n'+raw)
 info=json.loads(raw)
 v=info['release_id']
 version(v)
 check(info['version']==v and info['signature_key_id']==ID and info['app']=='rustdesk' and
       info['package_id']=='rustdesk' and info['schema_version']==1,'wrong app')
 chosen=[x for x in info['artifacts'] if (x['platform'],x['arch'],x['format'])==('linux',arch,fmt)]
 check(len(chosen)==1,'missing or duplicate format')
 f=chosen[0]
 name='rustdesk-'+v+'-'+arch+'.'+fmt
 check(f['file_name']==name and f['url']=='https://github.com/'+OWNER+'/releases/download/'+v+'/'+name,'URL mismatch')
 check(1000000<f['size']<900000000 and re.fullmatch('[0-9a-f]{64}',f['sha256']),'size or digest invalid')
 return v,f

def installed(fmt):
 if fmt=='deb':
  status,v=command('dpkg-query','-W','-f=' + chr(36)+'{db:Status-Abbrev} '+chr(36)+'{Version}','rustdesk').split()
  check(status=='ii','RustDesk is not installed')
  return v.split('-')[0]
 return command('rpm','-q','--qf','%{VERSION}','rustdesk')

def run(fmt,apply):
 arch=platform.machine()
 check(arch in ('x86_64','aarch64'),'unsupported architecture')
 if apply:
  check(os.geteuid()==0,'installation needs root')
  for p in (PROFILE,Path(__file__).resolve(),PROFILE.parent):
   check(p.stat().st_uid==0 and not (p.stat().st_mode & 0o022),'install the updater in a root-only writable directory')
 old=installed(fmt)
 profile=json.loads(PROFILE.read_bytes())
 with tempfile.TemporaryDirectory(prefix='yy-rd-') as temp:
  d=Path(temp)
  for name in ('rustdesk-update.json','rustdesk-update.json.sig'):
   download(SITE+name,d/name,1048576)
  v,f=select((d/'rustdesk-update.json').read_bytes(),(d/'rustdesk-update.json.sig').read_bytes(),profile,fmt,arch)
  print('Installed',old,'verified stable',v,'package',fmt,arch)
  if version(v)<=version(old) or not apply:return
  p=d/f['file_name']
  download(f['url'],p,f['size'])
  check(p.stat().st_size==f['size'],'size mismatch')
  sha=hashlib.sha256()
  with p.open('rb') as src:
   for part in iter(lambda:src.read(1048576),b''):sha.update(part)
  check(sha.hexdigest()==f['sha256'],'bad checksum')
  if fmt=='deb':
   package=command('dpkg-deb','-f',p,'Package')
   target=command('dpkg-deb','-f',p,'Version').split('-')[0]
   install=['dpkg','--install',p]
  else:
   package,target=command('rpm','-qp','--qf','%{NAME} %{VERSION}',p).split()
   install=['rpm','--upgrade',p]
  check(package=='rustdesk' and target==v,'package identity mismatch')
  check(installed(fmt)==old,'installed version changed during update')
  subprocess.run(install,check=True)
  check(installed(fmt)==v,'verify the installed package')
if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('format',choices=('deb','rpm','suse.rpm'))
 parser.add_argument('--apply',action='store_true')
 args=parser.parse_args()
 run(args.format,args.apply)
