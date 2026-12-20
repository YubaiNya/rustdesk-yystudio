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

    # Android sends each completed tap. Windows performs double-click recognition.
    # Don't compete with the long-press, drag or overlapping two-finger gestures.
    f="flutter/lib/common/widgets/remote_input.dart"
    after(f,"  makeGestures(BuildContext context) {",
          "\n    final quickClick = isAndroid && ffiModel.isPeerWindows && !widget.isCamera;")
    replace(f,"      DoubleTapGestureRecognizer:", "      if (!quickClick) DoubleTapGestureRecognizer:")
    replace(f,"                ..onHoldDragStart = onHoldDragStart",
            "                ..ylinkQuick = quickClick\n                ..onHoldDragStart = onHoldDragStart")
    replace(f,"          ..onDoubleFinerTap = onDoubleFinerTap",
            "          ..ylinkQuick = quickClick\n          ..onDoubleFinerTap = onDoubleFinerTap")
    f="flutter/lib/common/widgets/gestures.dart"
    for kind in ("HoldTapMove","DoubleFinerTap"):
        after(f,"class "+kind+"GestureRecognizer extends GestureRecognizer {",
              "\n  bool ylinkQuick = false;")
    replace(f,"""    _startFirstTapUpTimer();
    GestureBinding.instance.gestureArena.hold(tracker.pointer);""","""    _startFirstTapUpTimer();
    if (!ylinkQuick) GestureBinding.instance.gestureArena.hold(tracker.pointer);""")
    replace(f,"""    _trackers.remove(tracker.pointer);
    _firstTap = tracker;""","""    _trackers.remove(tracker.pointer);
    // Keep only a possible drag origin. Release this tap to the normal recognizer.
    if (ylinkQuick) tracker.entry.resolve(GestureDisposition.rejected);
    _firstTap = tracker;""")
    replace(f,"""    _startSecondTapDownTimer();
    GestureBinding.instance.gestureArena.hold(tracker.pointer);""","""    _startSecondTapDownTimer();
    if (!ylinkQuick) GestureBinding.instance.gestureArena.hold(tracker.pointer);""")
    after(f,"""        if (event.pointer == _secondTap!.pointer) {""","""
          if (ylinkQuick) {
            _stopSecondTapDownTimer();
            _secondTap = null;
            _trackers.remove(tracker.pointer);
            _freezeTracker(tracker);
            if (_isStart) {
              _isStart = false;
              onHoldDragEnd?.call(DragEndDetails());
            } else {
              tracker.entry.resolve(GestureDisposition.rejected);
            }
            return;
          }""")
    replace(f,"""      debugPrint("PointerUpEvent");
      _upTap.add(tracker.pointer);""","""      if (ylinkQuick && _trackers.length == 1 && _upTap.isEmpty) {
        // A lone completed tap can no longer be part of an overlapping two-finger tap.
        _isStart = false;
        _reset();
        GestureBinding.instance.gestureArena.release(tracker.pointer);
        return;
      }
      _upTap.add(tracker.pointer);""")
    replace(f,"""  void addAllowedPointer(PointerDownEvent event) {
    if (_firstTap != null) {""","""  void addAllowedPointer(PointerDownEvent event) {
    if (ylinkQuick && _trackers.isNotEmpty) {
      // A second simultaneous contact belongs to zoom or right-click.
      _reset();
      return;
    }
    if (_firstTap != null) {""")
    replace(f,"""      _firstTap = null;
      _reject(tracker);
      GestureBinding.instance.gestureArena.release(tracker.pointer);""","""      _firstTap = null;
      if (!ylinkQuick) {
        _reject(tracker);
        GestureBinding.instance.gestureArena.release(tracker.pointer);
      }""")
    replace(f,"    if (onHoldDragCancel != null) {",
            "    if (onHoldDragCancel != null && (!ylinkQuick || _isStart)) {")
    replace(f,"""      tracker = _firstTap;
    }
    // If tracker is still null, we rejected ourselves already
    if (tracker != null) {
      _reject(tracker);
    }
  }

  void _resolve()""","""      if (!ylinkQuick) tracker = _firstTap;
    }
    // If tracker is still null, we rejected ourselves already
    if (tracker != null) {
      _reject(tracker);
    }
  }

  void _resolve()""")
    replace(f,"""  void _reset() {
    _isStart = false;
    // debugPrint("reset");""","""  void _reset() {
    if (ylinkQuick && _isStart) _checkCancel();
    _isStart = false;
    // debugPrint("reset");""")
    replace("flutter/lib/common/widgets/remote_input.dart",
            "                ..onHoldDragCancel = onHoldDragCancel",
            """                ..onHoldDragCancel = quickClick
                    ? () { onHoldDragEnd(DragEndDetails()); }
                    : onHoldDragCancel""")

    # The Android framework already delivers these accessibility events to
    # Flutter. Replaying the same contact as pointer + 100 turns a single
    # click into an overlapping two-finger right-click on current Android.
    replace("flutter/lib/main.dart","""              ? (context, child) => AccessibilityListener(
                    child: MediaQuery(
                      data: MediaQuery.of(context).copyWith(
                        textScaler: TextScaler.linear(1.0),
                      ),
                      child: child ?? Container(),
                    ),
                  )""","""              ? (context, child) => MediaQuery(
                    data: MediaQuery.of(context).copyWith(
                      textScaler: TextScaler.linear(1.0),
                    ),
                    child: child ?? Container(),
                  )""")
    f="flutter/lib/common.dart"
    text=(root/f).read_text(encoding="utf-8")
    begin=text.index("/// Flutter can't not catch PointerMoveEvent")
    end=text.index("class AndroidPermissionManager",begin)
    obsolete=text[begin:end]
    if obsolete.count("class ") != 1 or obsolete.count("evt.pointer + offset") != 5:
        raise SystemExit("Review upstream accessible pointer handling")
    replace(f,obsolete,"")
