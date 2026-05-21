import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

class LogCompleteScreen extends StatefulWidget {
  const LogCompleteScreen({super.key});

  @override
  State<LogCompleteScreen> createState() => _LogCompleteScreenState();
}

class _LogCompleteScreenState extends State<LogCompleteScreen> {
  @override
  void initState() {
    super.initState();

    Future.delayed(const Duration(seconds: 30), () {
      if (!mounted) return;

      context.go('/patient-root-tab?tab=1');
    });
  }

  @override
  Widget build(BuildContext context) {
    return PopScope(
      canPop: false,
      child: Scaffold(
        body: Container(
          color: AppColors.pptBackground,
          child: SafeArea(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Center(
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    const Icon(
                      Icons.check_circle,
                      size: 80,
                      color: AppColors.pptMain,
                    ),

                    const SizedBox(height: 24),

                    const Text(
                      '기록되었습니다. 감사합니다!',
                      style: TextStyle(
                        fontSize: 24,
                        fontWeight: FontWeight.bold,
                      ),
                    ),

                    const SizedBox(height: 12),

                    const Text('잠시 후 이력 화면으로 이동합니다.'),

                    const SizedBox(height: 32),

                    FilledButton(
                      style: FilledButton.styleFrom(
                        backgroundColor: AppColors.pptMain,
                      ),
                      onPressed: () {
                        context.go('/patient-root-tab?tab=1');
                      },
                      child: const Text('지금 이동'),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
