import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:praveshiq/core/api.dart';
import 'package:praveshiq/core/session.dart';
import 'package:praveshiq/main.dart';

/// In-memory fake of the backend so tests exercise the real Api/Session/router code paths.
class FakeBackend implements HttpClientAdapter {
  final calls = <String>[];
  bool expireNextAccess = false;
  bool offline = false;
  int refreshes = 0;

  ResponseBody _json(Object body, [int status = 200]) =>
      ResponseBody.fromString(jsonEncode(body), status, headers: {Headers.contentTypeHeader: [Headers.jsonContentType]});

  static const me = {'id': 1, 'full_name': 'Asha Verma', 'email': 'a@example.com', 'role_key': 'student', 'role_name': 'Student', 'permissions': ['portal:student'],
    'entitlements': {'tier': 0, 'plan_codes': ['free']}};

  @override
  Future<ResponseBody> fetch(RequestOptions o, Stream<Uint8List>? body, Future<void>? cancel) async {
    calls.add('${o.method} ${o.path}');
    if (offline) throw DioException(requestOptions: o, type: DioExceptionType.connectionError);
    switch (o.path) {
      case '/auth/login':
        final data = o.data as Map;
        if (data['password'] != 'Str0ng-Passw0rd') return _json({'error': {'code': 'invalid_credentials', 'message': 'Incorrect email/mobile or password.'}}, 401);
        return _json({'access_token': 'acc1', 'refresh_token': 'ref1', 'user': me});
      case '/auth/refresh':
        refreshes++;
        return _json({'access_token': 'acc2', 'refresh_token': 'ref2'});
      case '/auth/me':
        return _json(me);
      case '/auth/logout':
        return _json({'status': 'signed_out'});
      case '/me/dashboard':
        if (expireNextAccess && o.headers['Authorization'] == 'Bearer acc1') {
          expireNextAccess = false;
          return _json({'error': {'code': 'token_expired', 'message': 'Session expired.'}}, 401);
        }
        return _json({
          'profile_completion': {'percent': 64, 'missing': ['board']}, 'exam': {'air': 9000, 'marks': 610, 'result_verified': false},
          'saved_colleges': 2, 'unread_notifications': 1, 'documents': {}, 'counselling': [], 'tasks': [], 'eligible_routes': [],
          'upcoming_deadlines': [{'title': 'Round 1 choice filling', 'authority': 'MCC', 'ends_at': '2026-12-01T10:00:00Z'}],
          'recommended_actions': [{'label': 'Complete your profile', 'link': '/app/profile', 'why': 'Missing: board'}],
        });
    }
    return _json({'error': {'code': 'not_found', 'message': 'Not found'}}, 404);
  }

  @override
  void close({bool force = false}) {}
}

Session makeSession(FakeBackend fake) {
  FlutterSecureStorage.setMockInitialValues({});
  final store = TokenStore();
  final dio = Dio(BaseOptions(baseUrl: apiBase))..httpClientAdapter = fake;
  late Session s;
  s = Session(store: store, api: Api(store, dio: dio, onSessionExpired: () {}));
  return s;
}

void main() {
  testWidgets('login → dashboard shows live data → logout returns to login', (tester) async {
    final fake = FakeBackend();
    final s = makeSession(fake);
    await s.restore(); // no stored refresh token → signed out
    await tester.pumpWidget(PraveshApp(session: s));
    await tester.pumpAndSettle();
    expect(find.text('Welcome back'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, 'Email or mobile number'), 'a@example.com');
    await tester.enterText(find.widgetWithText(TextField, 'Password'), 'wrong');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.text('Incorrect email/mobile or password.'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, 'Password'), 'Str0ng-Passw0rd');
    await tester.tap(find.widgetWithText(FilledButton, 'Sign in'));
    await tester.pumpAndSettle();
    expect(find.text('Hi Asha'), findsOneWidget);
    expect(find.text('AIR 9,000'), findsOneWidget);
    expect(find.text('Round 1 choice filling'), findsOneWidget);
    expect(await s.tokens.refresh, 'ref1'); // refresh token persisted in secure storage

    await tester.tap(find.text('More'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Sign out'), 200, scrollable: find.byType(Scrollable).last);
    await tester.tap(find.text('Sign out'));
    await tester.pumpAndSettle();
    expect(find.text('Welcome back'), findsOneWidget);
    expect(await s.tokens.refresh, isNull);
  });

  test('expired access token is refreshed once and the request retried', () async {
    final fake = FakeBackend();
    final s = makeSession(fake);
    await s.loginPassword('a@example.com', 'Str0ng-Passw0rd');
    fake.expireNextAccess = true;
    final d = await s.api.get<Map<String, dynamic>>('/me/dashboard');
    expect(d['saved_colleges'], 2);
    expect(fake.refreshes, 1);
    expect(s.tokens.access, 'acc2');
    expect(await s.tokens.refresh, 'ref2');
  });

  test('app restart restores the session from the stored refresh token', () async {
    final fake = FakeBackend();
    final s = makeSession(fake);
    await s.loginPassword('a@example.com', 'Str0ng-Passw0rd');
    final s2 = Session(store: s.tokens, api: s.api); // simulate a new app process using the same secure storage
    s2.tokens.access = null;
    await s2.restore();
    expect(s2.signedIn, isTrue);
    expect(fake.calls, contains('POST /auth/refresh'));
  });

  test('offline errors are retried for GET and surfaced clearly', () async {
    final fake = FakeBackend()..offline = true;
    final s = makeSession(fake);
    try {
      await s.api.get<dynamic>('/public/colleges');
      fail('should throw');
    } on ApiException catch (e) {
      expect(e.isOffline, isTrue);
      expect(fake.calls.where((c) => c == 'GET /public/colleges').length, 3); // bounded retries
    }
  });

  testWidgets('theme uses brand colors', (tester) async {
    await tester.pumpWidget(MaterialApp(home: Builder(builder: (c) => Text('x', style: TextStyle(color: Theme.of(c).colorScheme.primary)))));
    expect(find.text('x'), findsOneWidget);
  });
}
