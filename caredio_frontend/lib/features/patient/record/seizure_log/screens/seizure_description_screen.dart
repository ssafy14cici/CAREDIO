import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/core/mappers/seizure_mapper.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class SeizureDescriptionScreen extends ConsumerStatefulWidget {
  const SeizureDescriptionScreen({super.key});

  @override
  ConsumerState<SeizureDescriptionScreen> createState() =>
      _SeizureDescriptionScreenState();
}

class _SeizureDescriptionScreenState
    extends ConsumerState<SeizureDescriptionScreen> {
  final TextEditingController descriptionController = TextEditingController();

  @override
  void dispose() {
    descriptionController.dispose();
    super.dispose();
  }

  Future<void> submitSeizureLog() async {
    final seizureLog = ref.read(seizureLogProvider);

    final body = {
      "start_at": seizureLog.dateTime?.toUtc().toIso8601String(),

      "duration_sec": seizureLog.duration,

      "category": SeizureMapper.categoryToApi(seizureLog.seizureType),

      "seizure_type": seizureLog.detail,

      "intensity": SeizureMapper.intensityToApi(seizureLog.intensity),

      "is_warning": false,

      "trigger": seizureLog.trigger?.join(','),

      "content": descriptionController.text,
    };

    try {
      await dio.post('/api/v1/seizure-diaries', data: body);

      ref.read(seizureLogProvider.notifier).reset();

      if (!mounted) return;

      context.go('/log-complete');
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 설명 기록',
      header: '기억나는 상황이나 증상을 자유롭게 작성해주세요.',
      currentStep: 6,
      totalSteps: 7,

      onNext: submitSeizureLog,

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 32),

          TextField(
            controller: descriptionController,
            maxLines: 10,
            minLines: 8,
            textInputAction: TextInputAction.newline,

            decoration: InputDecoration(
              hintText:
                  '예:\n'
                  '갑자기 멍해졌고 약 1분 정도 반응이 없었습니다.\n'
                  '이후 팔과 다리에 경련이 나타났습니다.',

              alignLabelWithHint: true,

              enabledBorder: OutlineInputBorder(
                borderSide: BorderSide(color: Colors.black),
              ),

              focusedBorder: OutlineInputBorder(
                borderSide: BorderSide(color: AppColors.pptSoftBlue, width: 2),
              ),

              disabledBorder: OutlineInputBorder(
                borderSide: BorderSide(color: Colors.grey),
              ),

              contentPadding: const EdgeInsets.all(20),
            ),
          ),
        ],
      ),
    );
  }
}
