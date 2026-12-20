"""Check the assembled source tree, including the cross-platform integration."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(sys.argv.pop(1))
def read(p):
    return (ROOT/p).read_text(encoding='utf-8')

class Overlay(unittest.TestCase):
    def test_frame_feedback_is_negotiated_only_for_secure_desktop(self):
        self.assertEqual(read("libs/base/protos/message.proto").count('bool ylink_frame_ack = 1001;'), 2)
        self.assertIn("ylink_frame_ack: self.conn_type == ConnType::DEFAULT_CONN", read("src/client.rs"))
        self.assertIn("self.lr.ylink_frame_ack && self.stream.is_secured()",read("src/server/connection.rs"))
        self.assertIn("self.ylink_ack = pi.ylink_frame_ack && peer.is_secured()",read("src/client/io_loop.rs"))
        self.assertIn("if conn.ylink_flow.ready()",read("src/server/connection.rs"))
        self.assertIn("set_video_received(true)",read("src/client/io_loop.rs"))
        self.assertIn("set_login_request",read("src/client.rs"))
        self.assertIn("self.video_ack_required = lr.video_ack_required",read("src/server/connection.rs"))

    def test_fallback_keeps_secure_connection_and_auth(self):
        c=read("src/client.rs")
        self.assertIn("let ylink_tcp =",c)
        self.assertIn("if ylink_tcp && (!relay_conn.is_secured() || pk.is_none())",c)
        self.assertIn("peer.is_secured() && hash.yy_challenge.len() == 32",c)
        self.assertIn("verify_detached(", read("src/update_metadata.rs"))
        m=read("src/rendezvous_mediator.rs")
        self.assertIn("self.check_relay_request(&rr",m)
        self.assertIn("!is_reported_relay(&rr.relay_server",m)
        self.assertIn("remember_reported_relay(&relay_server",m)
        self.assertNotIn('.insert("force-always-relay".to_owned(), "Y".to_owned())',c)
        self.assertIn('self.get_option("force-always-relay")',c)
        self.assertIn("ylink_cancel",read("src/client/io_loop.rs"))

    def test_compatibility(self):
        self.assertIn('applicationId "cn.com.yystudio.desk"',read("flutter/android/app/build.gradle"))
        self.assertIn('android:label="YLink"',read("flutter/android/app/src/main/AndroidManifest.xml"))
        self.assertIn("YLink",read("flutter/lib/mobile/pages/home_page.dart"))
        self.assertIn("YLink",read("flutter/lib/desktop/pages/desktop_home_page.dart"))
        self.assertIn("YLink",read("flutter/windows/runner/Runner.rc"))
        cargo=re.search(r'(?m)^version = "(.*?)"',read("Cargo.toml"))[1]
        self.assertIn(f"version: {cargo}+",read("flutter/pubspec.yaml"))
        self.assertIn("https://desk.yystudio.com.cn/download/ylink/update.json", read("src/common.rs"))

    def test_timing_and_input(self):
        io=read("src/client/io_loop.rs")
        wiring=read("flutter/lib/common/widgets/remote_input.dart")
        self.assertIn("isAndroid && ffiModel.isPeerWindows", wiring)
        self.assertIn("if (!quickClick)", wiring)
        self.assertEqual(wiring.count("..ylinkQuick = quickClick"),2)
        self.assertNotIn("=> AccessibilityListener(",read("flutter/lib/main.dart"))
        self.assertNotIn("pointer: evt.pointer + offset",read("flutter/lib/common.dart"))
        self.assertIn("crate::ylink::signal_wait",read('src/client.rs'))
        self.assertIn("ylink_hover.drain(",io)
        self.assertNotIn("sleep(Duration(milliseconds: 10))",read("flutter/lib/models/input_model.dart"))
        self.assertIn("ylink::present(",read("src/client.rs"))
        self.assertIn("self.ylink_notify_rgba(_display)",read("src/flutter.rs"))
        self.assertIn("closeSession: false",read("flutter/lib/mobile/pages/remote_page.dart"))
if __name__=="__main__":unittest.main()
