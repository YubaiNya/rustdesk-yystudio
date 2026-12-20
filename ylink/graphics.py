"""YLink presentation changes for the actual Flutter build paths."""
def apply(root, replace, after, profile):
    f="src/flutter.rs"
    # The UI may hold a raw pointer to data until next_rgba. Never mutate that
    # buffer. The separate pending buffer holds at most one newer decoded image.
    after(f,"struct RgbaData {","""
    pending: Vec<u8>,
    newer: bool,""")
    replace(f,"""            if rgba_data.valid {
                return;
            } else {
                rgba_data.valid = true;
            }""","""            if rgba_data.valid {
                // The newest completed pixels replace the pending copy, never the borrowed one.
                std::mem::swap(&mut rgba.raw, &mut rgba_data.pending);
                rgba_data.newer = true;
                return;
            }
            rgba_data.valid = true;""")
    replace(f,"""        drop(rgba_write_lock);

        let mut is_sent = false;""","""        drop(rgba_write_lock);
        self.ylink_notify_rgba(display);
    }

    fn ylink_notify_rgba(&self, display: usize) {
        let mut is_sent = false;""")
    replace(f,"""        if let Some(rgba_data) = self.display_rgbas.write().unwrap().get_mut(&_display) {
            rgba_data.valid = false;
        }""","""        {
            let mut displays = self.display_rgbas.write().unwrap();
            let Some(slot) = displays.get_mut(&_display) else { return; };
            if !slot.newer {
                slot.valid = false;
                return;
            }
            std::mem::swap(&mut slot.data, &mut slot.pending);
            slot.newer = false;
        }
        // Notify outside the lock, including when the desktop has stopped moving.
        self.ylink_notify_rgba(_display);""")
    after(f,"""            if let Some(rgba_data) = self.display_rgbas.write().unwrap().get_mut(&display) {
                rgba_data.valid = false;""","\n                rgba_data.newer = false;")
    replace("flutter/lib/models/input_model.dart","""    if (_fling) {
      _stopFling = true;
    }
    for (var i = 0; i < 5; i++) {
      if (!_fling) {
        break;
      }
      sleep(Duration(milliseconds: 10));
    }
    _flingTimer?.cancel();""","""    // The timer runs on this same isolate. Blocking it can't finish the fling.
    _stopFling = true;
    _flingTimer?.cancel();
    _flingTimer = null;
    _fling = false;""")
    replace("flutter/lib/mobile/pages/remote_page.dart","""    await gFFI.close();""",
        """    // sessionClose was already dispatched for this page before the awaits.
    await gFFI.close(closeSession: false);""")
    replace("flutter/lib/common.dart","""          MaterialPageRoute(
            builder: (BuildContext context) => RemotePage(
                id: id,
                loginMethod: loginMethod,
                password: password,
                isSharedPassword: isSharedPassword,
                forceRelay: forceRelay),""","""          PageRouteBuilder<void>(
            transitionDuration: const Duration(milliseconds: 100),
            reverseTransitionDuration: const Duration(milliseconds: 80),
            transitionsBuilder: (context, animation, secondary, child) =>
                FadeTransition(opacity: animation, child: child),
            pageBuilder: (context, animation, secondary) => RemotePage(
                id: id,
                loginMethod: loginMethod,
                password: password,
                isSharedPassword: isSharedPassword,
                forceRelay: forceRelay),""")
