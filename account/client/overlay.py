"""Applied by tools/customize.py to the pinned upstream checkout."""
import re, json
from pathlib import Path

def apply(root, edit, profile):
    src=Path(__file__).resolve().parent
    def read(f):return (src/f).read_text(encoding="utf-8")
    manifest=(root/'Cargo.toml').read_text(encoding="utf-8")
    original=re.search(r'(?m)^version = "(\d+\.\d+\.\d+)"',manifest)[1]
    prefix,patch=original.rsplit('.',1)
    release=f'{prefix}.{int(patch)+1}'
    for name in ('Cargo.toml','libs/portable/Cargo.toml','Cargo.lock'):
        edit(name, f'version = "{original}"', f'version = "{release}"', 2 if name.endswith('.lock') else 1)
    flutter=(root/'flutter/pubspec.yaml').read_text(encoding='utf8')
    code=int(re.search(r'(?m)^version: '+re.escape(original)+r'\+(\d+)',flutter)[1])
    edit('flutter/pubspec.yaml', f'version: {original}+{code}', f'version: {release}+{code+1}',1)
    proto='libs/base/protos/message.proto'
    edit(proto,'  bool trusted_device_v2_supported = 19;', '  bool trusted_device_v2_supported = 19;\n  bytes yy_ticket = 20;',1)
    edit(proto,'message Hash {\n  string salt = 1;', 'message Hash {\n  bytes yy_challenge = 3;\n  string salt = 1;',1)
    edit('src/lib.rs','mod client;','mod client;\nmod yy_account;',1)
    (root/'src/yy_account.rs').write_text(read('yy_account.rs').replace('@@PUBLIC_KEY@@',json.dumps(profile['key'])),encoding='utf8',newline='\n')
    ffi='pub fn main_get_common(key: String) -> String {'
    edit('src/flutter_ffi.rs',ffi,ffi+'''
    if key == "yy-account-proof" {
        return crate::yy_account::enrollment();
    }''',1)
    model='flutter/lib/models/user_model.dart'
    edit(model,"import 'dart:async';","import 'dart:async';\nimport 'package:http/http.dart' as yyHttp;",1)
    edit(model,'class UserModel {','class UserModel {\n'+read('user_methods.dart'),1)
    edit(model,'  _parseAndUpdateUser(UserPayload user) {','  _parseAndUpdateUser(UserPayload user) {\n    yyStart();',1)
    edit(model,"    await bind.mainSetLocalOption(key: 'access_token', value: '');","    await yyUnbind();\n    await bind.mainSetLocalOption(key: 'access_token', value: '');",1)
    edit('src/ui_session_interface.rs','let token = LocalConfig::get_option("access_token");',
         'let token = crate::yy_account::signal_token();',1)
    client='src/client.rs'
    needle='    let password = if password.is_empty() {\n        // login without password'
    edit(client,needle,'''    if !request_approval && password.is_empty() && peer.is_secured() && hash.yy_challenge.len() == 32 {
        let target = {
            let state = lc.read().unwrap();
            (state.conn_type == ConnType::DEFAULT_CONN && state.other_server.is_none())
                .then(|| state.id.clone())
        };
        if let Some(id) = target {
            if let Some(grant) = crate::yy_account::ticket(id, &hash.yy_challenge).await {
                let mut out = lc.read().unwrap().create_login_msg(String::new(), String::new(), Vec::new());
                if let Some(message::Union::LoginRequest(req)) = out.union.as_mut() {
                    req.yy_ticket = grant.into();
                    if let Err(err) = peer.send(&out).await {
                        interface.on_error(&err.to_string());
                        return false;
                    }
                    return true;
                }
            }
        }
    }
'''+needle,1)
    host='src/server/connection.rs'
    edit(host,'    SwitchSides = 4,','    SwitchSides = 4,\n    YYAccount = 5,',1)
    edit(host,'        let hash = Hash {\n            salt,','''        let hash = Hash {
            yy_challenge: if stream.is_secured() {
                crate::yy_account::challenge().into()
            } else {
                Default::default()
            },
            salt,''',1)
    needle='            } else if self.is_recent_session(false) {'
    edit(host,needle,'''            } else if !lr.yy_ticket.is_empty() {
                let nonce = std::mem::take(&mut self.hash.yy_challenge);
                let grant = std::mem::take(&mut self.lr.yy_ticket);
                let permitted = self.stream.is_secured() && self.lr.union.is_none()
                    && self.lr.password.is_empty() && self.lr.username == Config::get_id()
                    && crate::yy_account::redeem(&self.lr.my_id, &nonce, &grant).await.is_some();
                if !permitted {
                    self.send_login_error(crate::client::LOGIN_MSG_PASSWORD_EMPTY).await;
                    return true;
                }
                self.set_conn_audit_primary_auth(ConnAuditPrimaryAuth::YYAccount);
                if !self.send_logon_response_and_keep_alive().await {
                    return false;
                }
                self.try_start_cm(lr.my_id, lr.my_name, self.authorized);
'''+needle,1)
    print(f'YYStudio {release}: upstream {original}, account devices v1')
