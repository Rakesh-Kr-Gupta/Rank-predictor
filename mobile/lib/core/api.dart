import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:material_ui/material_ui.dart';

/// Base URL is injected at build time:  flutter run --dart-define=API_BASE=https://api.example.com/api/v1
/// Default targets the Android emulator's host loopback.
const String apiBase = String.fromEnvironment('API_BASE', defaultValue: 'http://10.0.2.2:8000/api/v1');
const String webBase = String.fromEnvironment('WEB_BASE', defaultValue: 'http://10.0.2.2:5173');

class ApiException implements Exception {
  ApiException(this.status, this.code, this.message, [this.details]);
  final int status;
  final String code;
  final String message;
  final Object? details;
  bool get isOffline => code == 'network_error';
  bool get needsUpgrade => status == 402;
  @override
  String toString() => message;
}

/// Secure token storage (Keychain on iOS, EncryptedSharedPreferences/Keystore on Android).
class TokenStore {
  TokenStore([FlutterSecureStorage? storage]) : _s = storage ?? const FlutterSecureStorage();
  final FlutterSecureStorage _s;
  String? access;

  Future<String?> get refresh => _s.read(key: 'refresh_token');
  Future<void> save(String accessToken, String refreshToken) async {
    access = accessToken;
    await _s.write(key: 'refresh_token', value: refreshToken);
  }

  Future<void> clear() async {
    access = null;
    await _s.delete(key: 'refresh_token');
  }
}

/// HTTP client: bearer auth, single-flight token refresh on 401, bounded retry with backoff for
/// idempotent requests on network errors, uniform error mapping.
class Api {
  Api(this.tokens, {Dio? dio, this.onSessionExpired}) : dio = dio ?? Dio(BaseOptions(baseUrl: apiBase, connectTimeout: const Duration(seconds: 12), receiveTimeout: const Duration(seconds: 60))) {
    this.dio.interceptors.add(InterceptorsWrapper(onRequest: (o, h) {
      if (tokens.access != null) o.headers['Authorization'] = 'Bearer ${tokens.access}';
      h.next(o);
    }));
  }

  final TokenStore tokens;
  final Dio dio;
  final VoidCallback? onSessionExpired;
  Completer<bool>? _refreshing;

  Future<bool> refreshSession() async {
    if (_refreshing != null) return _refreshing!.future;
    final c = _refreshing = Completer<bool>();
    try {
      final rt = await tokens.refresh;
      if (rt == null) {
        c.complete(false);
      } else {
        // Same transport/config as the main client, but without the auth interceptor.
        final bare = Dio(dio.options.copyWith())..httpClientAdapter = dio.httpClientAdapter;
        final r = await bare.post<dynamic>('/auth/refresh', data: {'refresh_token': rt, 'device': 'mobile'});
        await tokens.save(r.data['access_token'] as String, r.data['refresh_token'] as String);
        c.complete(true);
      }
    } on DioException catch (e) {
      if (e.response?.statusCode == 401) {
        await tokens.clear();
        onSessionExpired?.call();
      }
      c.complete(false);
    } finally {
      _refreshing = null;
    }
    return c.future;
  }

  Future<T> request<T>(String method, String path, {Object? body, Map<String, dynamic>? query, void Function(int, int)? onSendProgress}) async {
    var attempt = 0;
    while (true) {
      attempt++;
      try {
        final r = await dio.request<dynamic>(path, data: body, queryParameters: query?..removeWhere((k, v) => v == null || v == ''),
            options: Options(method: method), onSendProgress: onSendProgress);
        return r.data as T;
      } on DioException catch (e) {
        final status = e.response?.statusCode ?? 0;
        if (status == 401 && attempt == 1 && !path.startsWith('/auth/login')) {
          if (await refreshSession()) continue;
        }
        final network = e.type == DioExceptionType.connectionError || e.type == DioExceptionType.connectionTimeout || e.type == DioExceptionType.receiveTimeout;
        if (network && method == 'GET' && attempt < 3) {
          await Future<void>.delayed(Duration(milliseconds: 400 * attempt * attempt));
          continue;
        }
        if (network) throw ApiException(0, 'network_error', "Can't reach the server. Check your connection and try again.");
        final err = (e.response?.data is Map) ? (e.response!.data as Map)['error'] as Map? : null;
        throw ApiException(status, (err?['code'] ?? 'http_error') as String, (err?['message'] ?? 'Request failed ($status)') as String, err?['details']);
      }
    }
  }

  Future<T> get<T>(String p, {Map<String, dynamic>? query}) => request<T>('GET', p, query: query);
  Future<T> post<T>(String p, [Object? body]) => request<T>('POST', p, body: body ?? {});
  Future<T> put<T>(String p, Object body) => request<T>('PUT', p, body: body);
  Future<T> patch<T>(String p, Object body) => request<T>('PATCH', p, body: body);
  Future<T> delete<T>(String p) => request<T>('DELETE', p);
}
