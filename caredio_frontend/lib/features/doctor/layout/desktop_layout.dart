import 'dart:ui';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:caredio_frontend/features/auth/auth_service.dart';
import 'package:window_manager/window_manager.dart';

class DesktopLayout extends StatelessWidget {
  final Widget child;

  const DesktopLayout({super.key, required this.child});

  void _handleResize(Size size) async {
    // window_manager 패키지가 설치되어 있어야 합니다.
    await windowManager.setSize(size);
    await windowManager.center();
    debugPrint('창 크기 변경 시도: ${size.width} x ${size.height}');
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Container(color: AppColors.pptBackground, child: child),
      floatingActionButton: FloatingActionButton(
        onPressed: () => _showSettingsDialog(context),
        backgroundColor: Colors.white,
        elevation: 2,
        child: const Icon(Icons.settings, color: Color(0xFF64748B)),
      ),
    );
  }

  void _showLogoutDialog(BuildContext context) {
    showDialog(
      context: context,
      barrierDismissible: true,
      builder: (BuildContext context) {
        return BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 5, sigmaY: 5),
          child: AlertDialog(
            backgroundColor: AppColors.pptBackground,
            shape: const RoundedRectangleBorder(
              borderRadius: BorderRadius.zero,
            ),
            contentPadding: const EdgeInsets.fromLTRB(24, 20, 24, 20),
            title: const Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.logout, color: AppColors.logoRed),
                SizedBox(height: 10),
                Text('로그아웃 확인'),
              ],
            ),
            content: const Text(
              '로그아웃 하시면 설정이 초기화 됩니다.\n계속하시겠습니까?',
              textAlign: TextAlign.center,
            ),
            actionsAlignment: MainAxisAlignment.center,
            actions: [
              Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  SizedBox(
                    width: double.infinity,
                    height: 40,
                    child: ElevatedButton(
                      onPressed: () async {
                        await logout();
                        if (!context.mounted) return;
                        Navigator.of(context).pop();
                        if (context.mounted) context.go('/');
                      },
                      style: ButtonStyle(
                        backgroundColor: WidgetStateProperty.all(
                          AppColors.logoRed,
                        ),
                        foregroundColor: WidgetStateProperty.all(Colors.white),
                        shape: WidgetStateProperty.all(
                          const RoundedRectangleBorder(
                            borderRadius: BorderRadius.zero,
                          ),
                        ),
                        overlayColor: WidgetStateProperty.all(
                          Colors.transparent,
                        ),
                        elevation: WidgetStateProperty.all(0),
                        side: WidgetStateProperty.all(
                          const BorderSide(color: Color(0xFFE0E0E0)),
                        ),
                      ),
                      child: const Text('로그아웃'),
                    ),
                  ),
                  const SizedBox(height: 8),
                  SizedBox(
                    width: double.infinity,
                    height: 40,
                    child: TextButton(
                      onPressed: () => Navigator.of(context).pop(),
                      style: ButtonStyle(
                        foregroundColor: WidgetStateProperty.all(Colors.black),
                        shape: WidgetStateProperty.all(
                          const RoundedRectangleBorder(
                            borderRadius: BorderRadius.zero,
                          ),
                        ),
                        side: WidgetStateProperty.all(
                          const BorderSide(color: Colors.grey),
                        ),
                        overlayColor: WidgetStateProperty.all(
                          Colors.transparent,
                        ),
                      ),
                      child: const Text('취소'),
                    ),
                  ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }

  void _showSettingsDialog(BuildContext context) {
    showDialog(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: AppColors.pptBackground,
        shape: const RoundedRectangleBorder(borderRadius: BorderRadius.zero),
        title: const Text(
          '시스템 설정',
          style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            _sizeOption(context, '일반 모드 (1280 x 800)', const Size(1280, 800)),
            _sizeOption(context, '와이드 모드 (1600 x 900)', const Size(1600, 900)),
            _sizeOption(context, '작은 화면 (1024 x 768)', const Size(1024, 768)),
            const Divider(),
            ListTile(
              leading: const Icon(Icons.logout, color: AppColors.logoRed),
              title: const Text('로그아웃'),
              onTap: () {
                Navigator.pop(context);
                _showLogoutDialog(context); // 기존에 구현하신 로그아웃 다이얼로그
              },
            ),
          ],
        ),
      ),
    );
  }

  Widget _sizeOption(BuildContext context, String label, Size size) {
    return ListTile(
      leading: const Icon(Icons.desktop_windows, size: 20),
      title: Text(label, style: const TextStyle(fontSize: 14)),
      onTap: () {
        _handleResize(size);
        Navigator.pop(context);
      },
    );
  }
}
