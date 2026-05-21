import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:caredio_frontend/core/contants/seizure_constants.dart';

class SeizureTriggerScreen extends ConsumerStatefulWidget {
  const SeizureTriggerScreen({super.key});

  @override
  ConsumerState<SeizureTriggerScreen> createState() =>
      _SeizureTriggerScreenState();
}

class _SeizureTriggerScreenState extends ConsumerState<SeizureTriggerScreen> {
  final Set<String> selectedTriggers = {};

  void toggleTrigger(String trigger) {
    setState(() {
      if (selectedTriggers.contains(trigger)) {
        selectedTriggers.remove(trigger);
      } else {
        selectedTriggers.add(trigger);
      }
    });
  }

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 트리거 기록',
      header: '잠재적인 트리거가 있었나요?',
      currentStep: 5,
      totalSteps: 7,

      onNext: () {
        ref.read(seizureLogProvider.notifier).setTrigger(selectedTriggers!);
        context.push('/seizure-log/description');
      },

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 12),

          const Center(
            child: Text(
              '여러 개를 선택할 수 있어요',
              style: TextStyle(fontSize: 14, color: Colors.grey),
            ),
          ),

          const SizedBox(height: 32),

          Wrap(
            spacing: 12,
            runSpacing: 12,

            children: SeizureConstants.triggers.map((trigger) {
              final isSelected = selectedTriggers.contains(trigger);

              return GestureDetector(
                onTap: () => toggleTrigger(trigger),

                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 180),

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
                        trigger,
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
