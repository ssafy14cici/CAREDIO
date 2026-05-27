import 'dart:async';
import 'package:caredio_frontend/features/auth/auth_token.dart';
import 'package:caredio_frontend/routes/app_router.dart';
import 'package:dio/dio.dart';
import 'package:jwt_decoder/jwt_decoder.dart';
import 'dart:io';

class CustomInterceptor extends Interceptor {
  final Dio dio;
  Completer<void>? _refreshCompleter;

  static const _tokenUrl =
      'https://auth.ssafywte.site/realms/oceansbio/protocol/openid-connect/token';

  CustomInterceptor(this.dio);

  @override
  void onRequest(
    RequestOptions options,
    RequestInterceptorHandler handler,
  ) async {
    await refreshIfNeeded();

    final token = AuthToken.instance.accessToken;
    if (token != null) {
      options.headers['Authorization'] = 'Bearer $token';
    }
    return handler.next(options);
  }

  @override
  void onResponse(Response response, ResponseInterceptorHandler handler) {
    return handler.next(response);
  }

  @override
  void onError(DioException err, ErrorInterceptorHandler handler) async {
    if (err.requestOptions.path.contains('/protocol/openid-connect/token')) {
      return handler.next(err);
    }

    if (err.response?.statusCode == 401) {
      try {
        await _doRefresh();

        final newToken = AuthToken.instance.accessToken;
        err.requestOptions.headers['Authorization'] = 'Bearer $newToken';

        final cloneReq = await dio.fetch(err.requestOptions);
        return handler.resolve(cloneReq);
      } catch (e) {
        _clearTokens();
        return handler.next(err);
      }
    }

    return handler.next(err);
  }

  Future<void> refreshIfNeeded() async {
    final token = AuthToken.instance.accessToken;
    if (token == null) return;

    final isExpired = JwtDecoder.isExpired(token);
    final remainingTime = JwtDecoder.getRemainingTime(token);

    if (!isExpired && remainingTime.inMinutes >= 1) return;

    try {
      await _doRefresh();
    } catch (e) {
      _clearTokens();
      appRouter.go('/');
    }
  }

  Future<void> _doRefresh() async {
    if (_refreshCompleter != null) {
      return _refreshCompleter!.future; // 진행 중이면 완료될 때까지 대기
    }

    _refreshCompleter = Completer<void>();

    try {
      final refreshToken = AuthToken.instance.refreshToken;
      final clientId = Platform.isWindows
          ? 'oceansbio-windows'
          : 'oceansbio-android';

      final response = await Dio().post(
        _tokenUrl,
        data: {
          'grant_type': 'refresh_token',
          'client_id': clientId,
          'refresh_token': refreshToken,
        },
        options: Options(contentType: Headers.formUrlEncodedContentType),
      );

      AuthToken.instance.setTokens(
        access: response.data['access_token'],
        refresh: response.data['refresh_token'],
      );

      _refreshCompleter!.complete();
    } catch (e) {
      _refreshCompleter!.completeError(e);
      appRouter.go('/');
    } finally {
      _refreshCompleter = null;
    }
  }

  void _clearTokens() {
    AuthToken.instance.accessToken = null;
    AuthToken.instance.refreshToken = null;
  }
}
