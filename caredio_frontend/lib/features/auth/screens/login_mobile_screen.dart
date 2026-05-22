import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:caredio_frontend/core/contants/auth_constants.dart';
import 'package:caredio_frontend/features/auth/auth_service.dart';
import 'package:url_launcher/url_launcher.dart';

class LoginMobileScreen extends StatefulWidget {
  const LoginMobileScreen({super.key});

  @override
  State<LoginMobileScreen> createState() => _LoginMobileScreenState();
}

class _LoginMobileScreenState extends State<LoginMobileScreen> {
  bool _isLoading = false;

  void _cancelLogin() {
    setState(() {
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.white,
      body: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Container(
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(16),
              ),
              child: Image.asset('assets/images/logo.png', width: 200),
            ),

            const SizedBox(height: 16),

            // 로그인 버튼 세트
            SizedBox(
              width: 200,
              height: 48,
              child: ElevatedButton(
                onPressed: _isLoading
                    ? null
                    : () async {
                        setState(() => _isLoading = true);

                        try {
                          final codeVerifier = generateCodeVerifier();
                          final codeChallenge = generateCodeChallenge(
                            codeVerifier,
                          );
                          await saveCodeVerifier(codeVerifier);

                          final authUri =
                              Uri.parse(
                                '${AuthConstants.keycloakBase}/auth',
                              ).replace(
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

                          await launchUrl(
                            authUri,
                            mode: LaunchMode.externalApplication,
                          );
                        } catch (e) {
                          debugPrint('Login error: $e');
                          setState(() => _isLoading = false);
                        }
                      },
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.pptMain,
                  foregroundColor: Colors.white,
                  disabledBackgroundColor: AppColors.pptMain.withValues(
                    alpha: 0.6,
                  ), // 비활성화 색상
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(8),
                  ),
                  elevation: 0,
                ),
                child: _isLoading
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(
                          color: Colors.white,
                          strokeWidth: 2,
                        ),
                      )
                    : const Text(
                        '로그인',
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w500,
                        ),
                      ),
              ),
            ),

            if (_isLoading) ...[
              const SizedBox(height: 12),
              TextButton(
                onPressed: _cancelLogin,
                child: const Text('취소', style: TextStyle(color: Colors.grey)),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
