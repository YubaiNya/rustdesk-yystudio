#!/usr/bin/env python3
"""Mirror only authenticated YYStudio release metadata. Keep packages on GitHub's CDN."""
from pathlib import Path
import argparse, base64, hashlib, json, os, re, shutil, subprocess, tempfile, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature

REPO='YubaiNya/rustdesk-yystudio'
ORIGIN='https://github.com/'+REPO+'/releases/'
KEY_ID='yystudio-ed25519-01'
CONTEXT=b'RustDesk update metadata v1\n'
NAME='rustdesk-update.json'
EXPECTED={(p,a,f) for p,arches,exts in [
 ('windows',('x86_64','aarch64'),('exe','msi')),
 ('macos',('x86_64','aarch64'),('dmg',)),
 ('linux',('x86_64','aarch64'),('deb','rpm','suse.rpm')),
 ('android',('aarch64','armv7','x86_64'),('apk',)),
 ('ios',('aarch64',),('ipa',)), ('source',('all',),('tar.gz',))
] for a in arches for f in exts}

YLINK={(platform,arch,fmt) for platform,arch,fmt in EXPECTED if platform in ('windows','android','source')}

def matrix(v):
 return YLINK if semver(v)>=(1,5,7) else EXPECTED

def require(ok,reason):
 if not ok:raise ValueError(reason)

def semver(v):
 require(re.fullmatch(r'(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})\.(0|[1-9]\d{0,4})',v),'invalid version')
 return tuple(map(int,v.split('.')))

def get(url,allow_missing=False):
 # Never include local cookies or authorization headers. Check TLS for all redirects.
 for version in ('-4','-6'):
  res=subprocess.run(['curl','-q',version,'--proto','=https','--proto-redir','=https','--silent','--location',
    '--max-redirs','5','--connect-timeout','10','--max-time','40','--max-filesize','1750000',
    '--retry','1','--user-agent','YYStudio-release-reader/1','--write-out','\n%{response_code}',url],
    stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
  body,_,status=res.stdout.rpartition(b'\n')
  if res.returncode==0 and status==b'200':return body
  if res.returncode==0 and allow_missing and status==b'404':return None
 raise RuntimeError('GitHub release metadata could not be downloaded over TLS')

def validate(profile,body,signature,release):
 require(profile['repository']==REPO,'wrong repository')
 sign=json.loads(signature)
 require(sign['schema_version']==1 and sign['algorithm']=='ed25519' and sign['key_id']==KEY_ID,'signature format')
 Ed25519PublicKey.from_public_bytes(bytes.fromhex(profile['signing'])).verify(base64.b64decode(sign['signature'],validate=True),CONTEXT+body)
 manifest=json.loads(body)
 v=manifest['release_id']
 semver(v)
 require(manifest['app']=='rustdesk' and manifest['version']==v and manifest['package_id']=='rustdesk'
    and manifest['signature_key_id']==KEY_ID and manifest['schema_version']==1,'wrong release')
 require(release['tag_name']==v and not release['draft'] and not release['prerelease'],'unexpected GitHub tag')
 files={f['name']:f for f in release['assets'] if f['state']=='uploaded'}
 require({NAME,NAME+'.sig','SHA256SUMS'}<=set(files),'incomplete release metadata')
 found=set()
 for a in manifest['artifacts']:
  ident=(a['platform'],a['arch'],a['format'])
  require(ident in matrix(v) and ident not in found,'unexpected or duplicate asset')
  found.add(ident)
  name=a['file_name']
  require(re.fullmatch('[a-zA-Z0-9_-][a-zA-Z0-9_.-]{3,150}',name) and name.startswith('rustdesk-'+v+'-')
    and name.endswith('.'+a['format']) and name in files,'unexpected package name')
  f=files[name]
  require(a['url']==ORIGIN+'download/'+v+'/'+name==f['browser_download_url'],'unexpected package origin')
  require(1000000<=a['size']==f['size']<900000000 and re.fullmatch('[0-9a-f]{64}',a['sha256']),'size or checksum missing')
  if f.get('digest'):require(f['digest']=='sha256:'+a['sha256'],'package digest mismatch')
 require(found==matrix(v) and len({a['file_name'] for a in manifest['artifacts']})==len(found),'missing package')
 return v

def commit(out,version,body,signature):
 live=out/('ylink' if matrix(version)==YLINK else 'current')
 folder=Path(tempfile.mkdtemp(prefix='release-',dir=out))
 old=live.resolve() if live.is_symlink() else None
 tmp=out/('next-'+folder.name)
 try:
  for name,data in [(NAME,body),(NAME+'.sig',signature),('update.json',json.dumps({'url':ORIGIN+'tag/'+version}).encode())]:
   file=folder/name
   file.write_bytes(data)
   file.chmod(0o644)
  folder.chmod(0o755)
  tmp.symlink_to(folder.name)
  tmp.replace(live)
 except BaseException:
  tmp.unlink(missing_ok=True)
  if live.resolve()!=folder:shutil.rmtree(folder)
  raise
 # This disposable web cache only contains public metadata, never application backups.
 if old and old.parent==out and old.name.startswith('release-') and old!=folder:
  for f in (NAME,NAME+'.sig','update.json'):(old/f).unlink(missing_ok=True)
  old.rmdir()

def embedded_metadata(release):
 # GitHub API and GitHub's release-assets CDN have separate availability.
 # Untrusted release notes must match both asset digests and the signed manifest.
 found=re.findall(r'<!-- yystudio-manifest-v1 ([A-Za-z0-9+/=]{1,60000}) ([A-Za-z0-9+/=]{1,2048}) -->',release.get('body') or '')
 require(len(found)==1,'release metadata unavailable')
 result=[]
 for name,encoded in zip([NAME,NAME+'.sig'],found[0]):
  data=base64.b64decode(encoded,validate=True)
  files=[a for a in release['assets'] if a['name']==name and a['state']=='uploaded']
  require(len(files)==1 and files[0].get('size')==len(data)
          and files[0].get('digest')=='sha256:'+hashlib.sha256(data).hexdigest(),'metadata digest mismatch')
  result.append(data)
 return tuple(result)

def sync(profile,out):
 out=Path(out).resolve()
 raw=get('https://api.github.com/repos/'+REPO+'/releases/latest',True)
 if raw is None:
  print('No stable release available, current files preserved.');return
 release=json.loads(raw)
 version=release['tag_name']
 new=semver(version)
 # An original client still points to current. A two-platform release
 # cannot replace the metadata used by the three paused platforms.
 active=out/'ylink'/NAME
 if active.is_file():
  require(semver(json.loads(active.read_bytes())['version'])<=new,'release rollback refused')
 path=out/('ylink' if matrix(version)==YLINK else 'current')/NAME
 if path.is_file():
  current=json.loads(path.read_bytes()).get('version')
  if current:
   require(semver(current)<=new,'release rollback refused')
   if current==version:
    validate(profile,path.read_bytes(),(path.parent/(NAME+'.sig')).read_bytes(),release)
    print('Verified active release',version);return
 prefix=ORIGIN+'download/'+version+'/'
 try:
  body=get(prefix+NAME)
  signature=get(prefix+NAME+'.sig')
 except RuntimeError:
  body,signature=embedded_metadata(release)
  print('Using release API metadata after a CDN transport error.')
 validate(profile,body,signature,release)
 commit(out,version,body,signature)
 print('Published verified release',version)

if __name__=='__main__':
 parser=argparse.ArgumentParser()
 parser.add_argument('--profile',default='/etc/rd-client/profile.json')
 parser.add_argument('--out',default='/var/lib/rd-client-releases')
 args=parser.parse_args()
 try:sync(json.loads(Path(args.profile).read_text()),args.out)
 except (ValueError,KeyError,TypeError,InvalidSignature,OSError,RuntimeError) as exc:
  print('Channel unchanged:',type(exc).__name__,str(exc)[:125],file=sys.stderr);sys.exit(1)
