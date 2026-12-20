import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:flutter_hbb/common/widgets/gestures.dart';

void main() {
  late List<String> events;
  Future<void> mount(WidgetTester t) async {
    events = [];
    await t.pumpWidget(Directionality(textDirection: TextDirection.ltr,
      child: RawGestureDetector(
        gestures: <Type, GestureRecognizerFactory>{
          TapGestureRecognizer: GestureRecognizerFactoryWithHandlers<TapGestureRecognizer>(
            () => TapGestureRecognizer(), (i) => i..onTap = () => events.add('click')),
          LongPressGestureRecognizer: GestureRecognizerFactoryWithHandlers<LongPressGestureRecognizer>(
            () => LongPressGestureRecognizer(), (i) => i..onLongPress = () => events.add('long')),
          HoldTapMoveGestureRecognizer: GestureRecognizerFactoryWithHandlers<HoldTapMoveGestureRecognizer>(
            () => HoldTapMoveGestureRecognizer(), (i) => i
              ..ylinkQuick = true
              ..onHoldDragStart = ((_) => events.add('down'))
              ..onHoldDragUpdate = ((_) => events.add('move'))
              ..onHoldDragEnd = ((_) => events.add('up'))
              ..onHoldDragCancel = () => events.add('up')),
          DoubleFinerTapGestureRecognizer: GestureRecognizerFactoryWithHandlers<DoubleFinerTapGestureRecognizer>(
            () => DoubleFinerTapGestureRecognizer(), (i) => i
              ..ylinkQuick = true
              ..onDoubleFinerTap = ((_) => events.add('right'))),
          CustomTouchGestureRecognizer: GestureRecognizerFactoryWithHandlers<CustomTouchGestureRecognizer>(
            () => CustomTouchGestureRecognizer(), (i) => i
              ..onOneFingerPanStart = ((_) => events.add('pan'))),
        }, child: Container(color:Colors.white))));
  }
  const p = Offset(100,100);
  testWidgets('a single tap completes on up, without a second click later', (t) async {
    await mount(t);
    await t.tapAt(p);
    expect(events,['click']);
    await t.pump(const Duration(milliseconds: 500));
    expect(events,['click']);
  });
  testWidgets('Windows gets two real clicks from a double tap', (t) async {
    await mount(t);
    await t.tapAt(p);
    await t.pump(const Duration(milliseconds: 100));
    await t.tapAt(p);
    expect(events,['click','click']);
    await t.pump(const Duration(milliseconds: 800));
    expect(events,['click','click']);
  });
  testWidgets('hold second tap and drag releases once', (t) async {
    await mount(t);
    await t.tapAt(p);
    await t.pump(const Duration(milliseconds: 110));
    final g = await t.startGesture(p);
    await t.pump(const Duration(milliseconds: 370));
    await g.moveBy(const Offset(54,2));
    await g.up();
    await t.pump(const Duration(milliseconds: 500));
    expect(events,['click','down','move','up']);
  });
  testWidgets('two overlapping fingers still right click', (t) async {
    await mount(t);
    final a=await t.startGesture(p);
    final b=await t.startGesture(const Offset(140,110));
    await a.up();
    await b.up();
    await t.pump(const Duration(milliseconds: 500));
    expect(events,['right']);
  });
  testWidgets('canceled tap never clicks', (t) async {
    await mount(t);
    final g=await t.startGesture(p);
    await g.cancel();
    await t.pump(const Duration(milliseconds: 600));
    expect(events,isEmpty);
  });
  testWidgets('a long press does not turn into a left click', (t) async {
    await mount(t);
    final g=await t.startGesture(p);
    await t.pump(const Duration(milliseconds: 720));
    await g.up();
    await t.pump(const Duration(milliseconds: 500));
    expect(events,['long']);
  });
  testWidgets('quick drag sends down and up, then another normal click', (t) async {
    await mount(t);
    await t.tapAt(p);
    await t.pump(const Duration(milliseconds: 90));
    final g=await t.startGesture(p);
    await g.moveBy(const Offset(54,1));
    await g.cancel();
    await t.pump(const Duration(milliseconds: 360));
    await t.tapAt(p);
    await t.pump(const Duration(milliseconds: 440));
    expect(events,['click','down','move','up','click']);
  });
  testWidgets('normal pan does not click', (t) async {
    await mount(t);
    final g=await t.startGesture(p);
    await g.moveBy(const Offset(60,15));
    await g.moveBy(const Offset(64,14));
    await g.up();
    await t.pump(const Duration(milliseconds: 510));
    expect(events,['pan']);
  });
  testWidgets('two distinct taps never synthesize a right click', (t) async {
    await mount(t);
    await t.tapAt(p);
    await t.pump(const Duration(milliseconds: 115));
    await t.tapAt(const Offset(400,400));
    await t.pump(const Duration(milliseconds: 510));
    expect(events,['click','click']);
  });
}
