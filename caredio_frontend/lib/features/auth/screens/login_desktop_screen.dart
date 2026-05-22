import 'dart:io';
import 'package:caredio_frontend/core/contants/auth_constants.dart';
import 'package:caredio_frontend/features/auth/auth_service.dart';
import 'package:caredio_frontend/features/auth/auth_token.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';
import 'dart:async';

Completer<String?>? _codeCompleter;

// ── Loopback 서버: authorization code 수신 ────────────────────────────────
Future<String?> _waitForCode() async {
  HttpServer? server;
  _codeCompleter = Completer<String?>();
  try {
    server = await HttpServer.bind(InternetAddress.loopbackIPv4, 49152);

    server.listen((request) async {
      if (request.uri.path == '/callback') {
        final code = request.uri.queryParameters['code'];
        request.response
          ..statusCode = 200
          ..headers.contentType = ContentType.html
          ..write(
            '<html><body><h2>로그인 완료! 앱으로 돌아가세요.</h2><script>window.close();</script></body></html>',
          )
          ..close();

        if (!_codeCompleter!.isCompleted) {
          _codeCompleter!.complete(code);
        }
      }
    });

    return await _codeCompleter!.future;
  } catch (e) {
    debugPrint('Loopback server error: $e');
    return null;
  } finally {
    await server?.close();
    _codeCompleter = null;
  }
}

// ── 화면 ─────────────────────────────────────────────────────────────────
class LoginDesktopScreen extends StatefulWidget {
  const LoginDesktopScreen({super.key});

  @override
  State<LoginDesktopScreen> createState() => _LoginDesktopScreenState();
}

class _LoginDesktopScreenState extends State<LoginDesktopScreen> {
  bool _isLoading = false;

  Future<void> _login() async {
    setState(() {
      _isLoading = true;
    });

    try {
      final codeVerifier = generateCodeVerifier();
      final codeChallenge = generateCodeChallenge(codeVerifier);

      if (Platform.isWindows) {
        // 서버 먼저 시작
        final codeFuture = _waitForCode();

        // 브라우저 먼저 열기
        final authUri = Uri.parse('${AuthConstants.keycloakBase}/auth').replace(
          queryParameters: {
            'response_type': 'code',
            'client_id': AuthConstants.clientId,
            'redirect_uri': AuthConstants.redirectUri,
            'scope': 'openid email profile',
            'code_challenge': codeChallenge,
            'code_challenge_method': 'S256',
            'prompt': 'login',
          },
        );

        debugPrint('Auth URL: $authUri');

        if (!await launchUrl(authUri, mode: LaunchMode.externalApplication)) {
          throw Exception('브라우저를 열 수 없습니다.');
        }

        // code 기다림
        final code = await codeFuture.timeout(
          const Duration(minutes: 2),
          onTimeout: () => null,
        );

        if (code == null) {
          throw Exception('코드 못 받음');
        }

        // 토큰 저장
        await handleAuthorizationCode(code, codeVerifier);

        // // API 테스트
        try {
          final response = await dio.get('/api/v1/auth/me');
          debugPrint('유저 정보: ${response.data}');
        } catch (e) {
          debugPrint('API 호출 실패: $e');
        }
        if (!context.mounted) return;
        context.go('/patients');
      }
    } catch (e) {
      debugPrint('Login error: $e');
    } finally {
      if (mounted) {
        setState(() => _isLoading = false);
      }
    }
  }

  void _cancelLogin() {
    if (_codeCompleter != null && !_codeCompleter!.isCompleted) {
      _codeCompleter!.complete(null);
    }
    setState(() {
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.grey[100],
      body: Center(
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 40, vertical: 48),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(16),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.1),
                blurRadius: 20,
                offset: const Offset(0, 10),
              ),
            ],
          ),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Image.asset('assets/images/logo.png', width: 200),
              const SizedBox(height: 32),

              SizedBox(
                width: 300,
                height: 48,
                child: ElevatedButton.icon(
                  onPressed: _isLoading ? null : _login,
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF0078D4),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(8),
                    ),
                  ),
                  icon: _isLoading
                      ? const SizedBox(
                          width: 18,
                          height: 18,
                          child: CircularProgressIndicator(
                            color: Colors.white,
                            strokeWidth: 2,
                          ),
                        )
                      : const Icon(Icons.login, color: Colors.white),
                  label: Text(
                    _isLoading ? '로그인 중...' : '로그인',
                    style: const TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w500,
                      color: Colors.white,
                    ),
                  ),
                ),
              ),
              // 로그인 중일 때 취소 버튼 추가
              if (_isLoading)
                TextButton(
                  onPressed: _cancelLogin,
                  child: const Text('취소', style: TextStyle(color: Colors.grey)),
                ),
            ],
          ),
        ),
      ),
    );
  }
}
