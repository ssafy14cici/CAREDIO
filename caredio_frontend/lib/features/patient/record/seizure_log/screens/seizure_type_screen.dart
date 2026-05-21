import 'package:caredio_frontend/core/contants/seizure_constants.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class SeizureTypeScreen extends ConsumerStatefulWidget {
  const SeizureTypeScreen({super.key});

  @override
  ConsumerState<SeizureTypeScreen> createState() => _SeizureTypeScreenState();
}

class _SeizureTypeScreenState extends ConsumerState<SeizureTypeScreen> {
  String? selectedType;

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 유형 기록',
      header: '어떤 형태의 발작이었나요?',
      currentStep: 2,
      totalSteps: 7,

      onNext: () {
        if (selectedType == null) return;

        ref.read(seizureLogProvider.notifier).setSeizureType(selectedType!);

        context.push('/seizure-log/detail');
      },

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 40),

          ...SeizureConstants.categories.map((type) {
            final isSelected = selectedType == type;

            return Padding(
              padding: const EdgeInsets.only(bottom: 16),

              child: InkWell(
                borderRadius: BorderRadius.circular(20),

                onTap: () {
                  setState(() {
                    selectedType = type;
                  });
                },

                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 200),

                  width: double.infinity,

                  padding: const EdgeInsets.all(20),

                  decoration: BoxDecoration(
                    color: AppColors.pptBackground,

                    borderRadius: BorderRadius.circular(20),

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
                          type,
                          style: TextStyle(
                            fontSize: 18,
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
