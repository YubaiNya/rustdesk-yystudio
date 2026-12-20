"""Release checks and detached signatures. Never execute a downloaded build on this runner."""
import base64, datetime as dt, hashlib, json, os, re, shutil, subprocess, sys, tarfile, tempfile, zipfile
from pathlib import Path
here=Path(__file__).resolve().parent.parent
profile=json.loads((here/'profile.json').read_text())
repo=profile['repository']
app_id='cn.com.yystudio.desk'
signer_id='yystudio-ed25519-01'
dest=Path('release')
raw=Path('raw')
expected={'windows':['x86_64','aarch64'],'android':['aarch64','armv7','x86_64']}
extensions={'windows':['exe','msi'],'macos':['dmg'],'linux':['deb','rpm','suse.rpm'],'android':['apk'],'ios':['ipa']}
ctx=b'RustDesk update metadata v1\n'

def require(condition,message):
 if not condition:raise ValueError(message)

def execute(*args,env=None):
 # Credentials are provided only to the process that needs them.
 clean={k:v for k,v in os.environ.items() if not k.startswith('YY_') and k not in {'GH_TOKEN','GITHUB_TOKEN'}}
 if env:clean.update(env)
 return subprocess.check_output(args,env=clean,text=True).strip()

def digest(p):
 with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def api(path):
 return json.loads(execute('gh','api','repos/'+path,env={'GH_TOKEN':os.environ['GH_TOKEN']}))

def can_release(v,event):
 # The first release that adds a new authentication mode needs a live test
 # of the finished artifacts before the normal signing job may proceed.
 return v not in ('1.5.6','1.5.7') or event=='workflow_dispatch'

def validate_run():
 run_id=os.environ['BUILD_ID']
 require(run_id.isdigit() and repo==os.environ['GITHUB_REPOSITORY'],'unexpected context')
 run=api(f'{repo}/actions/runs/{run_id}')
 require(run['path']=='.github/workflows/build.yml' and run['head_repository']['full_name']==repo and
         run['head_branch']=='main' and run['conclusion']=='success' and
         run['event'] in ('push','workflow_dispatch','schedule'),'untrusted run')
 files=api(f'{repo}/actions/runs/{run_id}/artifacts?per_page=100')['artifacts']
 names={r['name'] for r in files if not r['expired'] and r['name'].startswith('dist-')}
 wanted={'dist-'+k+'-'+a for k,ls in expected.items() for a in ls}|{'dist-sources'}
 if not names and run['event']=='schedule':print('Nothing new');return
 require(names==wanted,'incomplete artifacts '+str(wanted-names))
 v=api('rustdesk/rustdesk/releases/latest')['tag_name']
 require(re.fullmatch(r'\d+\.\d+\.\d+',v),'unstable tag')
 upd=api('rustdesk/rustdesk/commits/'+v)['sha']
 require(re.fullmatch('[0-9a-f]{40}',upd),'unknown upstream commit')
 # YYStudio uses a distinct patch number, preserving monotonic updates.
 prefix,patch=v.rsplit('.',1)
 v=f'{prefix}.{int(patch)+2}'
 if not can_release(v,os.environ.get('GITHUB_EVENT_NAME')):
  print('Waiting for client acceptance tests.');return
 if v in ('1.5.6','1.5.7'):
  require(run['head_sha']==os.environ['GITHUB_SHA'],'test and release commits differ')
 if any(x['tag_name']==v and not x['draft'] for x in api(repo+'/releases?per_page=100')):
  print('Already published');return
 with open(os.environ['GITHUB_OUTPUT'],'a') as f:print(f'ready=yes\nversion={v}\ncommit={upd}',file=f)

def verify_source(version):
 p=raw/'dist-sources/src-yy.tar.gz'
 with tarfile.open(p,'r:gz') as t:
  def read(name):
   node=t.getmember('./'+name)
   require(node.isfile() and node.size<5_000_000,name+' is invalid')
   return t.extractfile(node).read().decode()
  require(read('YY-UPSTREAM').splitlines()[0]==os.environ['UPSTREAM_SHA'],'different upstream commit')
  require('version = "'+version+'"' in read('Cargo.toml')[:200],'wrong client version')
  cfg=read('libs/hbb_common/src/config.rs')
  for field in ['id','api','key']:require(profile[field] in cfg,'missing default '+field)
  require('("allow-auto-update".to_owned(), "Y".to_owned())' in cfg,'missing auto update')
  require(profile['api']+'/download/ylink/update.json' in read('src/common.rs'),'wrong update endpoint')
  require(', '.join(map(str,bytes.fromhex(profile['signing']))) in read('src/update_metadata.rs'),'update key mismatch')
  require('github.com/'+repo+'/releases/download/' in read('src/updater/artifact.rs'),'wrong download origin')
  require(app_id in read('flutter/android/app/build.gradle'),'Android identity mismatch')
  require('yy_account::ticket' in read('src/client.rs') and 'yy_account::redeem' in read('src/server/connection.rs'),'missing account authentication')
  require('yy_account::signal_token()' in read('src/ui_session_interface.rs'),'incorrect service credential audience')
  require('YLink' in read('flutter/windows/runner/Runner.rc') and 'android:label="YLink"' in read('flutter/android/app/src/main/AndroidManifest.xml'),'wrong labels')
  require('ylink_frame_ack' in read('src/client.rs') and 'ylink_flow.ready()' in read('src/server/connection.rs'),'missing flow control')
  require('yyEnroll()' in read('flutter/lib/models/user_model.dart'),'missing device enrollment')
  require('GNU AFFERO GENERAL PUBLIC LICENSE' in read('LICENCE'),'source license missing')
 shutil.copyfile(p,dest/f'rustdesk-{version}-yystudio-source.tar.gz')

def validate_binary(p,fmt):
 require(p.is_file() and not p.is_symlink() and 1_000_000<p.stat().st_size<900_000_000,'bad artifact size: '+p.name)
 with p.open('rb') as f:
  head=f.read(8)
  if fmt=='dmg':
   f.seek(-512,2);require(f.read(4)==b'koly','bad DMG')
  elif fmt in ('apk','ipa'):
   with zipfile.ZipFile(p) as z:
    require(z.testzip() is None,'ZIP CRC')
    if fmt=='apk':
     require('AndroidManifest.xml' in z.namelist() and any(x.endswith('/librustdesk.so') for x in z.namelist()),'bad apk')
    else:require(any(re.fullmatch('Payload/[^/]+[.]app/Info.plist',x) for x in z.namelist()),'bad IPA')
  else:
   magic={'exe':b'MZ','msi':bytes.fromhex('d0cf11e0a1b11ae1'),'deb':b'!<arch>\n','rpm':bytes.fromhex('edabeedb'),'suse.rpm':bytes.fromhex('edabeedb')}
   require(head.startswith(magic[fmt]),'bad binary header '+p.name)

def prepare():
 v=os.environ['VERSION']
 dest.mkdir(exist_ok=False)
 verify_source(v)
 for platform,arches in expected.items():
  for arch in arches:
   directory=raw/f'dist-{platform}-{arch}'
   for fmt in extensions[platform]:
    files=list(directory.rglob('*.'+fmt.split('.')[-1]))
    if fmt.endswith('rpm'):files=[f for f in files if ('suse' in f.name.lower())==(fmt=='suse.rpm')]
    require(len(files)==1,f'{directory} expected {fmt}')
    path=files[0]
    validate_binary(path,fmt)
    suffix='ios-aarch64-unsigned' if platform=='ios' else arch
    name=f'rustdesk-{v}-{suffix}.{fmt}'
    if fmt=='apk':name=f'rustdesk-{v}-android-{arch}.apk'
    shutil.copyfile(path,dest/name)
    print('Validated',name)

def android():
 tools=Path(os.environ['ANDROID_HOME'])/'build-tools'
 ver=max((d for d in tools.iterdir() if re.fullmatch(r'\d+\.\d+\.\d+',d.name)),key=lambda d:tuple(map(int,d.name.split('.'))))
 with tempfile.TemporaryDirectory() as d:
  key=Path(d)/'app.p12'
  key.write_bytes(base64.b64decode(os.environ['YY_ANDROID_KEY'],validate=True))
  for apk in sorted(dest.glob('*.apk')):
   aligned=Path(d)/'aligned.apk'
   execute(ver/'zipalign','-f','-P','16','4',apk,aligned)
   execute(ver/'apksigner','sign','--ks',key,'--ks-key-alias','yystudio','--ks-pass','env:STORE_PASS','--out',apk,aligned,env={'STORE_PASS':os.environ['YY_ANDROID_PASS']})
   check=execute(ver/'apksigner','verify','--verbose','--print-certs',apk)
   require('certificate SHA-256 digest: '+profile['android_cert'] in check,'unexpected signing certificate')
   manifest=execute(ver/'aapt','dump','badging',apk)
   require("package: name='"+app_id+"'" in manifest and "versionName='"+os.environ['VERSION']+"'" in manifest,'wrong package name or version')
   apk.with_suffix('.apk.idsig').unlink(missing_ok=True)
   print('APK signature verified',apk.name)

def sign(payload,private,public):
 with tempfile.TemporaryDirectory() as d:
  tmp=Path(d)
  for name,data in [('private.der',private),('public.der',public),('payload',payload)]: (tmp/name).write_bytes(data)
  args=['openssl','pkeyutl','-rawin','-keyform','DER','-in',tmp/'payload']
  execute(*args,'-sign','-inkey',tmp/'private.der','-out',tmp/'sig')
  execute(*args,'-verify','-pubin','-inkey',tmp/'public.der','-sigfile',tmp/'sig')
  return base64.b64encode((tmp/'sig').read_bytes()).decode()

def manifest():
 v=os.environ['VERSION']
 entries=[]
 for p in sorted(dest.iterdir()):
  fmt=p.suffix[1:]
  if p.name.endswith('.suse.rpm'):fmt='suse.rpm'
  if p.name.endswith('.tar.gz'):fmt='tar.gz'
  osname={'msi':'windows','exe':'windows','deb':'linux','rpm':'linux','suse.rpm':'linux','ipa':'ios','apk':'android','dmg':'macos','tar.gz':'source'}[fmt]
  arch=next((a for a in ('x86_64','aarch64','armv7') if a in p.name),'all')
  entries.append(dict(file_name=p.name,platform=osname,format=fmt,arch=arch,size=p.stat().st_size,sha256=digest(p),url=f'https://github.com/{repo}/releases/download/{v}/{p.name}'))
 data=dict(schema_version=1,app='rustdesk',package_id='rustdesk',version=v,release_id=v,published_at=dt.datetime.now(dt.timezone.utc).isoformat(),signature_key_id=signer_id,artifacts=entries)
 msg=(json.dumps(data,indent=2)+'\n').encode()
 private=bytes.fromhex('302e020100300506032b657004220420')+base64.b64decode(os.environ['YY_UPDATE_SEED'],validate=True)
 public=bytes.fromhex('302a300506032b6570032100')+bytes.fromhex(profile['signing'])
 sig=dict(schema_version=1,algorithm='ed25519',key_id=signer_id,signature=sign(ctx+msg,private,public))
 (dest/'rustdesk-update.json').write_bytes(msg)
 (dest/'rustdesk-update.json.sig').write_text(json.dumps(sig)+'\n')
 checks=''.join(f'{digest(p)}  {p.name}\n' for p in sorted(dest.iterdir()))
 (dest/'SHA256SUMS').write_text(checks)
 print('Signed',len(entries),'artifacts')
if __name__=='__main__':
 os.umask(0o077)
 {'guard':validate_run,'prepare':prepare,'android':android,'manifest':manifest}[sys.argv[1]]()
