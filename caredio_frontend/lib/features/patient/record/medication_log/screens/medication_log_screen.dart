import 'package:caredio_frontend/features/patient/record/widgets/record_date_picker.dart';
import 'package:caredio_frontend/features/patient/record/widgets/record_time_picker.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter/cupertino.dart';
import 'package:flutter/services.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';

class MedicationLogScreen extends StatefulWidget {
  const MedicationLogScreen({super.key});

  @override
  State<MedicationLogScreen> createState() => _MedicationLogScreenState();
}

class _MedicationLogScreenState extends State<MedicationLogScreen> {
  final TextEditingController _nameController = TextEditingController();
  final TextEditingController _dosageController = TextEditingController();
  final TextEditingController _noteController = TextEditingController();

  DateTime selectedDate = DateTime.now();
  TimeOfDay selectedTime = TimeOfDay.now();

  final List<String> units = ['밀리그램', '밀리리터', '그램'];
  final List<String> unitCodes = ['mg', 'ml', 'g'];
  int selectedUnitIndex = 0;

  bool _isFormValid = false;

  @override
  void initState() {
    super.initState();
    _nameController.addListener(_updateButtonState);
    _dosageController.addListener(_updateButtonState);
  }

  @override
  void dispose() {
    _nameController.removeListener(_updateButtonState);
    _dosageController.removeListener(_updateButtonState);
    _nameController.dispose();
    _dosageController.dispose();
    _noteController.dispose();
    super.dispose();
  }

  void _updateButtonState() {
    final bool isNameFilled = _nameController.text.trim().isNotEmpty;
    final bool isDosageFilled = _dosageController.text.trim().isNotEmpty;

    setState(() {
      _isFormValid = isNameFilled && isDosageFilled;
    });
  }

  Future<void> _submitData() async {
    final name = _nameController.text.trim();
    final dosage = _dosageController.text.trim();
    final note = _noteController.text.trim();

    final combinedDateTime = DateTime(
      selectedDate.year,
      selectedDate.month,
      selectedDate.day,
      selectedTime.hour,
      selectedTime.minute,
    );

    String formattedDate = combinedDateTime.toIso8601String();

    if (!formattedDate.contains('Z') && !formattedDate.contains('+')) {
      formattedDate = "${formattedDate}+09:00"; // 한국 표준시 기준
    }

    final Map<String, dynamic> requestData = {
      "medicine_name": name,
      "dosage": int.tryParse(dosage) ?? 0,
      "taken_at": formattedDate,
      "unit": unitCodes[selectedUnitIndex],
      "note": note.isEmpty ? null : note,
    };

    debugPrint("전송 데이터: $requestData");
    try {
      await dio.post('/api/v1/medication-diary/', data: requestData);

      if (!mounted) return;

      context.go('/log-complete');
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('복용 일지 기록'),
        backgroundColor: AppColors.pptBackground,
      ),
      body: Container(
        color: AppColors.pptBackground,
        child: Column(
          children: [
            Expanded(
              child: SingleChildScrollView(
                padding: const EdgeInsets.all(24),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Text(
                      '복용 날짜와 시간을 선택 해주세요.',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    RecordDatePicker(
                      selectedDate: selectedDate,
                      onDateChanged: (date) =>
                          setState(() => selectedDate = date),
                    ),
                    RecordTimePicker(
                      title: '복용 시간',
                      selectedTime: selectedTime,
                      onPressed: () async {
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

                                  dayPeriodColor: WidgetStateColor.resolveWith((
                                    states,
                                  ) {
                                    if (states.contains(WidgetState.selected)) {
                                      return AppColors.pptMain; // 선택됨
                                    }
                                    return Colors.grey.shade200; // 선택 안됨
                                  }),

                                  dayPeriodTextColor:
                                      WidgetStateColor.resolveWith((states) {
                                        if (states.contains(
                                          WidgetState.selected,
                                        )) {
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
                        if (picked != null)
                          setState(() => selectedTime = picked);
                      },
                    ),
                    const SizedBox(height: 32),
                    const Text(
                      '복용 약물은 무엇인가요?',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _nameController,
                      decoration: const InputDecoration(
                        hintText: "ex) 레베티라세탐",
                        enabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: Colors.black),
                        ),

                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(
                            color: AppColors.pptSoftBlue,
                            width: 2,
                          ),
                        ),

                        disabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: Colors.grey),
                        ),
                      ),
                    ),
                    const SizedBox(height: 32),
                    const Text(
                      '복용 당 용량은 얼마인가요?',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 8),
                    Row(
                      children: [
                        Expanded(
                          flex: 2,
                          child: TextField(
                            controller: _dosageController,
                            keyboardType: TextInputType.number,
                            inputFormatters: [
                              FilteringTextInputFormatter.digitsOnly,
                            ],
                            decoration: const InputDecoration(
                              hintText: "복용량",
                              enabledBorder: OutlineInputBorder(
                                borderSide: BorderSide(color: Colors.black),
                              ),

                              focusedBorder: OutlineInputBorder(
                                borderSide: BorderSide(
                                  color: AppColors.pptSoftBlue,
                                  width: 2,
                                ),
                              ),

                              disabledBorder: OutlineInputBorder(
                                borderSide: BorderSide(color: Colors.grey),
                              ),
                              contentPadding: EdgeInsets.symmetric(
                                horizontal: 10,
                              ),
                            ),
                          ),
                        ),
                        const SizedBox(width: 10),
                        Expanded(
                          flex: 1,
                          child: SizedBox(
                            height: 60,
                            child: CupertinoPicker(
                              itemExtent: 32,
                              onSelectedItemChanged: (index) =>
                                  setState(() => selectedUnitIndex = index),
                              children: units
                                  .map(
                                    (u) => Center(
                                      child: Text(
                                        u,
                                        style: const TextStyle(fontSize: 16),
                                      ),
                                    ),
                                  )
                                  .toList(),
                            ),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 32),
                    const Text(
                      '메모(선택)',
                      style: TextStyle(fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 8),
                    TextField(
                      controller: _noteController,
                      maxLines: 3,
                      decoration: const InputDecoration(
                        hintText: "특이사항을 적어주세요.",
                        enabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: Colors.black),
                        ),

                        focusedBorder: OutlineInputBorder(
                          borderSide: BorderSide(
                            color: AppColors.pptSoftBlue,
                            width: 2,
                          ),
                        ),

                        disabledBorder: OutlineInputBorder(
                          borderSide: BorderSide(color: Colors.grey),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(24),
              child: SizedBox(
                width: double.infinity,
                height: 54,
                child: FilledButton(
                  style: FilledButton.styleFrom(
                    backgroundColor: AppColors.pptMain,
                  ),
                  onPressed: _isFormValid ? _submitData : null,
                  child: const Text('추가하기', style: TextStyle(fontSize: 18)),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
