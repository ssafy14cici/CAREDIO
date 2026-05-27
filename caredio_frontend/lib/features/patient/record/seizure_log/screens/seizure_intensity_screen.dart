import 'package:caredio_frontend/core/contants/seizure_constants.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

class SeizureIntensityScreen extends ConsumerStatefulWidget {
  const SeizureIntensityScreen({super.key});

  @override
  ConsumerState<SeizureIntensityScreen> createState() =>
      _SeizureIntensityScreenState();
}

class _SeizureIntensityScreenState
    extends ConsumerState<SeizureIntensityScreen> {
  String? selectedIntensity;

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 강도 기록',
      header: '얼마나 강렬했나요?',
      currentStep: 4,
      totalSteps: 7,

      onNext: () {
        if (selectedIntensity == null) return;

        ref.read(seizureLogProvider.notifier).setIntensity(selectedIntensity!);

        context.push('/seizure-log/trigger');
      },

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 32),

          ...SeizureConstants.intensities.map((intensity) {
            final isSelected = selectedIntensity == intensity;

            return Padding(
              padding: const EdgeInsets.only(bottom: 14),

              child: InkWell(
                borderRadius: BorderRadius.circular(16),

                onTap: () {
                  setState(() {
                    selectedIntensity = intensity;
                  });
                },

                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 200),

                  width: double.infinity,

                  padding: const EdgeInsets.symmetric(
                    horizontal: 20,
                    vertical: 18,
                  ),

                  decoration: BoxDecoration(
                    color: AppColors.pptBackground,

                    borderRadius: BorderRadius.circular(16),

                    border: Border.all(
                      color: isSelected
                          ? AppColors.pptMain
                          : Colors.grey.shade300,

                      width: 2,
                    ),
                  ),

                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          intensity,
                          style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w600,

                            color: isSelected
                                ? AppColors.pptMain
                                : Colors.black,
                          ),
                        ),
                      ),

                      if (isSelected)
                        Icon(Icons.check_circle, color: AppColors.pptMain),
                    ],
                  ),
                ),
              ),
            );
          }),
        ],
      ),
    );
  }
}
