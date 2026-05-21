import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class LogoutDialog extends StatelessWidget {
  const LogoutDialog({super.key});

  @override
  Widget build(BuildContext context) {
    final double screenWidth = MediaQuery.of(context).size.width;
    final bool isDesktop = screenWidth > 600;

    return AlertDialog(
      insetPadding: EdgeInsets.symmetric(
        horizontal: isDesktop ? (screenWidth - 400) / 2 : 40,
      ),
      title: Text('로그아웃', style: TextStyle(fontSize: isDesktop ? 22 : 18)),
      content: Text(
        isDesktop ? '현재 세션을 종료하고 로그인 화면으로 돌아가시겠습니까?' : '로그아웃 하시겠습니까?',
        style: TextStyle(fontSize: isDesktop ? 16 : 14),
      ),
      actions: [
        TextButton(onPressed: () => context.pop(), child: const Text('취소')),
        ElevatedButton(
          onPressed: () {
            context.pop();
            context.go('/');
          },
          style: ElevatedButton.styleFrom(
            backgroundColor: Colors.red,
            foregroundColor: Colors.white,
          ),
          child: const Text('확인'),
        ),
      ],
    );
  }
}
