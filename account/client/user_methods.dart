  static const _yyServer = 'https://desk.yystudio.com.cn';
  static const _yyOption = 'yy-account-session';
  Timer? _yyTimer;
  bool _yyBusy = false;
  int _yyEpoch = 0;
  String? _yyLastList;

  void yyStart() {
    if (isWeb) return;
    _yyTimer ??= Timer.periodic(const Duration(seconds: 45), (_) => yyEnroll());
    Future<void>.delayed(const Duration(seconds: 2), yyEnroll);
  }

  Future<void> yyUnbind() async {
    _yyEpoch++;
    _yyTimer?.cancel();
    _yyTimer = null;
    _yyLastList = null;
    if (!isWeb && (await bind.mainGetOption(key: _yyOption)).isNotEmpty) {
      await bind.mainSetOption(key: _yyOption, value: '');
    }
  }

  Future<void> yyEnroll() async {
    if (!isLogin || _yyBusy || isWeb) return;
    _yyBusy = true;
    final epoch = _yyEpoch;
    final client = yyHttp.Client();
    try {
      final token = bind.mainGetLocalOption(key: 'access_token');
      if (token.isEmpty || await bind.mainGetApiServer() != _yyServer) return;
      final proof = await bind.mainGetCommon(key: 'yy-account-proof');
      if (proof.isEmpty) return;
      final req = yyHttp.Request('POST', Uri.parse('$_yyServer/api/yy/v1/enroll'))
        ..followRedirects = false
        ..headers.addAll({'Content-Type': 'application/json', 'Authorization': 'Bearer $token', 'Accept': 'application/json'})
        ..body = proof;
      final res = await client.send(req).timeout(const Duration(seconds: 8));
      final body = await res.stream.bytesToString().timeout(const Duration(seconds: 6));
      bool current() => epoch == _yyEpoch && isLogin && token == bind.mainGetLocalOption(key: 'access_token');
      if (!current()) return;
      if (res.statusCode == 401 || res.statusCode == 403) {
        if ((await bind.mainGetOption(key: _yyOption)).isNotEmpty && current()) {
          await bind.mainSetOption(key: _yyOption, value: '');
        }
        return;
      }
      if (res.statusCode != 200) return;
      final data = jsonDecode(body) as Map<String, dynamic>;
      final handle = data['handle'] as String;
      if (handle.isNotEmpty && !RegExp(r'^[0-9a-f]{64}$').hasMatch(handle)) return;
      final existing = await bind.mainGetOption(key: _yyOption);
      if (!current()) return;
      if (existing != handle) {
        await bind.mainSetOption(key: _yyOption, value: handle);
      }
      final list = data['revision'] as String;
      if (current() && _yyLastList != list) {
        await gFFI.abModel.pullAb(force: ForcePullAb.listAndCurrent, quiet: true);
        if (current()) _yyLastList = list;
      }
    } catch (_) {
      // An older server or a network outage leaves ordinary RustDesk available.
    } finally {
      client.close();
      _yyBusy = false;
    }
  }
