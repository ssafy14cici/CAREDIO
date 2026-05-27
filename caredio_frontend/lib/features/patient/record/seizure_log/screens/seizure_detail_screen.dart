import 'package:caredio_frontend/core/contants/seizure_constants.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class SeizureDetailScreen extends ConsumerStatefulWidget {
  const SeizureDetailScreen({super.key});

  @override
  ConsumerState<SeizureDetailScreen> createState() =>
      _SeizureDetailScreenState();
}

class _SeizureDetailScreenState extends ConsumerState<SeizureDetailScreen> {
  String? selectedDetail;

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 상세 기록',
      header: '어떤 증상이 나타났나요?',
      currentStep: 3,
      totalSteps: 7,

      onNext: () {
        if (selectedDetail == null) return;

        ref.read(seizureLogProvider.notifier).setDetail(selectedDetail!);

        context.push('/seizure-log/intensity');
      },

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 32),

          Wrap(
            spacing: 12,
            runSpacing: 12,

            children: SeizureConstants.details.map((detail) {
              final isSelected = selectedDetail == detail;

              return GestureDetector(
                onTap: () {
                  setState(() {
                    selectedDetail = detail;
                  });
                },

                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 200),

                  padding: const EdgeInsets.symmetric(
                    horizontal: 18,
                    vertical: 14,
                  ),

                  decoration: BoxDecoration(
                    color: AppColors.pptBackground,

                    borderRadius: BorderRadius.circular(999),

                    border: Border.all(
                      color: isSelected
                          ? AppColors.pptMain
                          : Colors.grey.shade300,

                      width: 2,
                    ),
                  ),

                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Text(
                        detail,
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w600,

                          color: isSelected ? AppColors.pptMain : Colors.black,
                        ),
                      ),

                      if (isSelected) ...[
                        const SizedBox(width: 8),

                        Icon(
                          Icons.check_circle,
                          size: 18,
                          color: AppColors.pptMain,
                        ),
                      ],
                    ],
                  ),
                ),
              );
            }).toList(),
          ),
        ],
      ),
    );
  }
}
