import 'package:material_ui/material_ui.dart';

import 'api.dart';

/// App-wide authentication state. Listened to by the router for redirects.
class Session extends ChangeNotifier {
  Session({TokenStore? store, Api? api}) {
    tokens = store ?? TokenStore();
    this.api = api ?? Api(tokens, onSessionExpired: _expired);
  }

  late final TokenStore tokens;
  late final Api api;
  Map<String, dynamic>? user;
  bool ready = false;

  bool get signedIn => user != null;
  List<String> get permissions => ((user?['permissions'] as List?) ?? const []).cast<String>();
  bool can(String p) => permissions.contains('*') || permissions.contains(p);
  bool get isStudent => can('portal:student');

  /// Restore a session on app start (or after an app restart) from the stored refresh token.
  Future<void> restore() async {
    try {
      if (await tokens.refresh != null && await api.refreshSession()) {
        user = await api.get<Map<String, dynamic>>('/auth/me');
      }
    } on ApiException {
      user = null;
    } finally {
      ready = true;
      notifyListeners();
    }
  }

  Future<Map<String, dynamic>> _accept(Map<String, dynamic> r) async {
    if (r['access_token'] != null) {
      await tokens.save(r['access_token'] as String, r['refresh_token'] as String);
      user = (r['user'] as Map<String, dynamic>?) ?? await api.get<Map<String, dynamic>>('/auth/me');
      notifyListeners();
    }
    return r;
  }

  Future<Map<String, dynamic>> loginPassword(String id, String pw) async =>
      _accept(await api.post<Map<String, dynamic>>('/auth/login', {'identifier': id, 'password': pw, 'device': 'mobile-app'}));
  Future<Map<String, dynamic>> loginOtp(String target, String code) async =>
      _accept(await api.post<Map<String, dynamic>>('/auth/otp/login', {'target': target, 'code': code, 'device': 'mobile-app'}));
  Future<void> completeMfa(String token, String code) async => _accept(await api.post<Map<String, dynamic>>('/auth/mfa/verify', {'mfa_token': token, 'code': code}));
  Future<void> register(Map<String, dynamic> body) async => _accept(await api.post<Map<String, dynamic>>('/auth/register', body));
  Future<void> reloadMe() async {
    user = await api.get<Map<String, dynamic>>('/auth/me');
    notifyListeners();
  }

  Future<void> logout() async {
    final rt = await tokens.refresh;
    if (rt != null) {
      try {
        await api.post<dynamic>('/auth/logout', {'refresh_token': rt});
      } on ApiException {
        // best effort
      }
    }
    await tokens.clear();
    user = null;
    notifyListeners();
  }

  void _expired() {
    user = null;
    notifyListeners();
  }
}

/// Simple inherited access to the session from any widget.
class SessionScope extends InheritedNotifier<Session> {
  const SessionScope({super.key, required Session session, required super.child}) : super(notifier: session);
  static Session of(BuildContext c) => c.dependOnInheritedWidgetOfExactType<SessionScope>()!.notifier!;
  static Session read(BuildContext c) => (c.getElementForInheritedWidgetOfExactType<SessionScope>()!.widget as SessionScope).notifier!;
}

extension SessionX on BuildContext {
  Session get session => SessionScope.read(this);
  Api get api => SessionScope.read(this).api;
}
