"""YYStudio client overlay. Apply only to a clean checkout of an approved upstream tag."""
from pathlib import Path
import base64, json, re, sys
profile=json.loads((Path(__file__).resolve().parents[1]/'profile.json').read_text(encoding='utf8'))
root=Path(sys.argv[1] if len(sys.argv)>1 else '.').resolve()
owner,repo=profile['repository'].split('/')
assert (owner,repo)==('YubaiNya','rustdesk-yystudio')
assert profile['api']=='https://desk.yystudio.com.cn'
assert profile['id']=='desk.yystudio.com.cn:21116'
assert len(base64.b64decode(profile['key'],validate=True))==32
pub=bytes.fromhex(profile['signing'])
assert len(pub)==32
def edit(path,before,after,n=None):
 p=root/path
 text=p.read_text(encoding='utf8')
 if not text.count(before) or (n is not None and text.count(before)!=n):
  raise SystemExit(f'Upstream changed: review {path} ({text.count(before)} matches)')
 p.write_text(text.replace(before,after),encoding='utf8',newline='\n')
cfg='libs/hbb_common/src/config.rs'
# Defaults are lower priority than explicit user or administrator settings. No forced relay.
defaults={'custom-rendezvous-server':profile['id'],'api-server':profile['api'],'key':profile['key'],'allow-auto-update':'Y'}
lines=',\n        '.join('('+json.dumps(k)+'.to_owned(), '+json.dumps(v)+'.to_owned())' for k,v in defaults.items())
base='pub static ref DEFAULT_SETTINGS: RwLock<HashMap<String, String>> = '
edit(cfg,base+'Default::default();',base+'RwLock::new(HashMap::from([\n        '+lines+',\n    ]));',1)
common='src/common.rs'
edit(common,'["rustdesk", "rustdesk", "releases", "tag",',f'["{owner}", "{repo}", "releases", "tag",',2)
edit(common,'let (request, url) =\n        hbb_common::version_check_request(hbb_common::VER_TYPE_RUSTDESK_CLIENT.to_string());',
     'let url = "'+profile['api']+'/download/ylink/update.json".to_owned();',1)
edit(common,'client.post(&url).json(&request).send().await','client.get(&url).send().await',2)
edit(common,'https://api.rustdesk.com/version/latest',profile['api']+'/download/ylink/update.json')
for path in (common,'src/updater/artifact.rs'):
 edit(path,'github.com/rustdesk/rustdesk/releases/',f'github.com/{owner}/{repo}/releases/')
edit('src/updater/artifact.rs','owner != "rustdesk"',f'owner != "{owner}"',1)
edit('src/updater/artifact.rs','repo != "rustdesk"',f'repo != "{repo}"',1)
# Replace the trusted update public key, preserving the complete upstream signature verifier.
meta='src/update_metadata.rs'
source=(root/meta).read_text(encoding='utf8')
keys=re.search(r'const TRUSTED_UPDATE_KEYS:.*?public_key: \[([^]]+)\]',source,re.S)
if not keys: raise SystemExit('Unknown metadata key format')
edit(meta,keys.group(1),', '.join(str(x) for x in pub),1)
edit(meta,'2026-ed25519-main','yystudio-ed25519-01')
for path in ['flutter/lib/mobile/pages/connection_page.dart','flutter/lib/desktop/pages/desktop_home_page.dart']:
 edit(path,'https://rustdesk.com/download',profile['api']+'/download/')
# Stable separate package ID allows installation next to the official APK. Keep the upstream JNI namespace.
edit('flutter/android/app/build.gradle','applicationId "com.carriez.flutter_hbb"','applicationId "cn.com.yystudio.desk"',1)
edit('flutter/android/app/build.gradle','signingConfig signingConfigs.release','// APK signing is performed in a separate release job.',1)
assert 'relay-server' not in defaults
assert 'verify_detached(' in (root/meta).read_text()
print('Checked YYStudio defaults, dedicated update origin, Ed25519 key and Android package ID.')


import runpy
runpy.run_path(str(Path(__file__).resolve().parents[1]/'account/client/overlay.py'))['apply'](root,edit,profile)
runpy.run_path(str(Path(__file__).resolve().parents[1]/'ylink/overlay.py'))['apply'](root,edit,profile)
