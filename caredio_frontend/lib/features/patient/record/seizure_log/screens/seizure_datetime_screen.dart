import 'package:caredio_frontend/features/patient/record/seizure_log/layout/seizure_layout.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/providers/seizure_log_provider.dart';
import 'package:caredio_frontend/features/patient/record/widgets/record_date_picker.dart';
import 'package:caredio_frontend/features/patient/record/widgets/record_time_picker.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

class SeizureDatetimeScreen extends ConsumerStatefulWidget {
  const SeizureDatetimeScreen({super.key});

  @override
  ConsumerState<SeizureDatetimeScreen> createState() =>
      _SeizureDatetimeScreenState();
}

class _SeizureDatetimeScreenState extends ConsumerState<SeizureDatetimeScreen> {
  DateTime selectedDate = DateTime.now();

  TimeOfDay selectedTime = TimeOfDay.now();

  final TextEditingController durationController = TextEditingController();

  @override
  void dispose() {
    durationController.dispose();
    super.dispose();
  }

  Future<void> pickDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: selectedDate,
      firstDate: DateTime(2020),
      lastDate: DateTime.now(),
    );

    if (picked != null) {
      setState(() {
        selectedDate = picked;
      });
    }
  }

  Future<void> pickTime() async {
    final picked = await showTimePicker(
      context: context,
      initialTime: selectedTime,
      builder: (context, child) {
        return Theme(
          data: Theme.of(context).copyWith(
            colorScheme: const ColorScheme.dark(
              primary: AppColors.pptMain, // 헤더/선택 색상
              onPrimary: AppColors.pptBackground, // 헤더 텍스트
              surface: AppColors.pptMain, // 배경
              onSurface: AppColors.pptBackground, // 일반 텍스트
            ),
            timePickerTheme: TimePickerThemeData(
              backgroundColor: AppColors.pptBackground,
              hourMinuteTextColor: AppColors.pptBackground,
              dialHandColor: AppColors.pptSkyBlue,
              dialBackgroundColor: AppColors.pptMain,
              hourMinuteColor: AppColors.pptMain,
              entryModeIconColor: AppColors.pptBackground,

              dayPeriodColor: WidgetStateColor.resolveWith((states) {
                if (states.contains(WidgetState.selected)) {
                  return AppColors.pptMain; // 선택됨
                }
                return Colors.grey.shade200; // 선택 안됨
              }),

              dayPeriodTextColor: WidgetStateColor.resolveWith((states) {
                if (states.contains(WidgetState.selected)) {
                  return Colors.white; // 선택 텍스트
                }
                return Colors.black; // 미선택 텍스트
              }),

              dayPeriodShape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
              ),
            ),
          ),
          child: child!,
        );
      },
    );

    if (picked != null) {
      setState(() {
        selectedTime = picked;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return SeizureLayout(
      title: '발작 일지 날짜 기록',
      header: '언제 일어났나요?',
      currentStep: 1,
      totalSteps: 7,

      onNext: () {
        final dateTime = DateTime(
          selectedDate.year,
          selectedDate.month,
          selectedDate.day,
          selectedTime.hour,
          selectedTime.minute,
        );

        final duration = int.tryParse(durationController.text) ?? 0;

        final notifier = ref.read(seizureLogProvider.notifier);

        notifier.setDateTime(dateTime);
        notifier.setDuration(duration);

        context.push('/seizure-log/type');
      },

      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const SizedBox(height: 12),

          RecordDatePicker(
            selectedDate: selectedDate,
            onDateChanged: (date) {
              setState(() {
                selectedDate = date;
              });
            },
          ),

          const SizedBox(height: 32),

          RecordTimePicker(
            title: '발작 시간',
            selectedTime: selectedTime,
            onPressed: pickTime,
          ),

          const SizedBox(height: 32),
          Row(
            children: [
              const Text(
                '지속 시간(초)',
                style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
              ),
              Spacer(),
              SizedBox(
                width: 120,
                child: TextField(
                  controller: durationController,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    border: OutlineInputBorder(),
                    hintText: '예: 120',
                  ),
                ),
              ),
            ],
          ),
        ],
      ),
    );
  }
}
