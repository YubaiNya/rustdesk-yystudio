import pathlib, subprocess, sys, tempfile, unittest, re
P=pathlib.Path
repo=P(__file__).resolve().parents[2]
original=P(sys.argv.pop(1)).resolve()
files=['Cargo.toml','Cargo.lock','flutter/pubspec.yaml','flutter/android/app/build.gradle','src/common.rs','src/lib.rs','src/ui_session_interface.rs','src/server/connection.rs','src/client.rs','src/flutter_ffi.rs','libs/base/protos/message.proto','src/update_metadata.rs','src/updater/artifact.rs','flutter/lib/models/user_model.dart','flutter/lib/desktop/pages/desktop_home_page.dart','flutter/lib/mobile/pages/connection_page.dart','libs/portable/Cargo.toml']
files.extend(['flutter/lib/common/widgets/remote_input.dart','flutter/lib/common/widgets/gestures.dart','src/rendezvous_mediator.rs','src/flutter.rs','src/client/io_loop.rs',
 'flutter/lib/models/input_model.dart','flutter/lib/mobile/pages/remote_page.dart',
 'flutter/lib/common.dart','flutter/windows/runner/Runner.rc','flutter/android/app/src/main/AndroidManifest.xml',
 'flutter/lib/desktop/widgets/tabbar_widget.dart','flutter/lib/mobile/pages/home_page.dart','flutter/lib/main.dart'])
class Overlay(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.tmp=tempfile.TemporaryDirectory()
  cls.dst=P(cls.tmp.name)
  for f in files+['libs/hbb_common/src/config.rs']:
   path=cls.dst/f
   path.parent.mkdir(parents=True,exist_ok=True)
   sub='libs/hbb_common/' if f.startswith('libs/hbb_common/') else ''
   path.write_bytes(subprocess.check_output(['git','-C',str(original/sub),'show','HEAD:'+f[len(sub):]]))
  subprocess.run([sys.executable,'-B',str(repo/'tools/customize.py'),str(cls.dst)],check=True)
 @classmethod
 def tearDownClass(cls):cls.tmp.cleanup()
 def read(self,name):return (self.dst/name).read_text(encoding='utf8')
 def test_version(self):
  self.assertIn('version = "1.5.7"', self.read('Cargo.toml')[:120])
  self.assertIn('version: 1.5.7+75',self.read('flutter/pubspec.yaml')[:2500])
 def test_both_ends(self):
  self.assertIn('bytes yy_ticket = 20;', self.read('libs/base/protos/message.proto')[:3500])
  self.assertTrue('yy_account::ticket' in self.read('src/client.rs'))
  self.assertTrue('yy_account::redeem' in self.read('src/server/connection.rs'))
 def test_auth_safety(self):
  server=self.read('src/server/connection.rs')
  self.assertTrue('self.check_id_whitelist().await' in server)
  self.assertTrue('self.stream.is_secured()' in server)
  self.assertTrue('if !self.validate_password(allow_logon_screen_password)' in server)
  self.assertTrue('yy-ticket' not in self.read('src/common.rs'))
 def test_distinct_signal_authority(self):
  ui=self.read('src/ui_session_interface.rs')
  self.assertTrue('let token = crate::yy_account::signal_token();' in ui)
  self.assertNotIn('let token = LocalConfig::get_option("access_token");',ui)
  self.assertTrue('secure_tcp(&mut socket, &key)' in self.read('src/client.rs'))
  self.assertTrue('peer.is_secured() && hash.yy_challenge' in self.read('src/client.rs'))
 def test_lifecycle(self):
  model=self.read('flutter/lib/models/user_model.dart')
  self.assertTrue('yyEnroll' in model and 'yyUnbind' in model and 'Timer.periodic' in model)
if __name__=='__main__':unittest.main()
