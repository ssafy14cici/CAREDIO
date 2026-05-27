import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class SeizureLayout extends StatelessWidget {
  final Widget child;
  final String title;
  final String header;
  final int currentStep;
  final int totalSteps;
  final VoidCallback? onNext;
  final VoidCallback? onBack;
  final bool canProceed;

  const SeizureLayout({
    super.key,
    required this.child,
    required this.header,
    required this.title,
    required this.currentStep,
    required this.totalSteps,
    this.onNext,
    this.onBack,
    this.canProceed = true,
  });

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: AppColors.pptBackground,

      appBar: AppBar(
        backgroundColor: AppColors.pptBackground,
        title: Text(title),
        leading: onBack != null
            ? IconButton(onPressed: onBack, icon: const Icon(Icons.arrow_back))
            : null,
      ),

      // 하단 버튼 고정
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: SizedBox(
            width: double.infinity,
            height: 52,
            child: FilledButton(
              style: FilledButton.styleFrom(backgroundColor: AppColors.pptMain),
              onPressed: canProceed ? onNext : null,
              child: Text(currentStep == 6 ? '추가' : '다음'),
            ),
          ),
        ),
      ),

      body: SafeArea(
        child: Column(
          children: [
            // progress
            LinearProgressIndicator(
              value: currentStep / totalSteps,
              color: AppColors.pptMain,
              backgroundColor: AppColors.pptSubLightBlue,
            ),

            // 스크롤 영역만 확장
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(
                      header,
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 22,
                        fontWeight: FontWeight.bold,
                      ),
                    ),

                    const SizedBox(height: 24),

                    child,
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
