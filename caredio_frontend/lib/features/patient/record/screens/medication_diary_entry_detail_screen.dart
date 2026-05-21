import 'package:caredio_frontend/features/patient/record/widgets/record_time_picker.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/cupertino.dart';
import 'package:flutter/services.dart';

class MedicationDiaryEntryDetailScreen extends StatefulWidget {
  final int medicineId;

  const MedicationDiaryEntryDetailScreen({super.key, required this.medicineId});

  @override
  State<MedicationDiaryEntryDetailScreen> createState() =>
      _MedicationDiaryEntryDetailScreenState();
}

class _MedicationDiaryEntryDetailScreenState
    extends State<MedicationDiaryEntryDetailScreen> {
  bool isLoading = true;

  bool isEditing = false;

  Map<String, dynamic>? medicationDiary;

  DateTime selectedDate = DateTime.now();

  TimeOfDay selectedTime = TimeOfDay.now();

  final TextEditingController medicineNameController = TextEditingController();

  final TextEditingController dosageController = TextEditingController();

  final TextEditingController memoController = TextEditingController();

  final List<String> units = ['밀리그램', '밀리리터', '그램'];
  final List<String> unitCodes = ['mg', 'ml', 'g'];

  int selectedUnitIndex = 0;

  Future<void> fetchMedicationDiaryDetail() async {
    try {
      final response = await dio.get(
        '/api/v1/medication-diary/${widget.medicineId}',
      );

      final data = response.data['data'];

      medicationDiary = data;

      final takenAt = DateTime.parse(data['taken_at']);

      selectedDate = takenAt;

      selectedTime = TimeOfDay(hour: takenAt.hour, minute: takenAt.minute);

      medicineNameController.text = data['medicine_name'] ?? '';

      dosageController.text = data['dosage'].toString();

      memoController.text = data['memo'] ?? '';

      final unit = data['unit'] ?? '밀리그램';

      final index = units.indexOf(unit);

      selectedUnitIndex = index == -1 ? 0 : index;

      setState(() {
        isLoading = false;
      });
    } on DioException catch (e) {
      debugPrint('Dio Error: ${e.message}');
    } catch (e) {
      debugPrint('Unexpected Error: $e');
    }
  }

  Future<void> updateMedicationDiary() async {
    try {
      final takenAt = DateTime(
        selectedDate.year,
        selectedDate.month,
        selectedDate.day,
        selectedTime.hour,
        selectedTime.minute,
      ).toUtc();

      await dio.patch(
        '/api/v1/medication-diary/${widget.medicineId}',
        data: {
          "taken_at": takenAt.toIso8601String(),

          "medicine_name": medicineNameController.text,

          "dosage": int.tryParse(dosageController.text),

          "unit": unitCodes[selectedUnitIndex],

          "memo": memoController.text,
        },
      );

      setState(() {
        isEditing = false;
      });
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  Future<void> deleteMedicationDiary() async {
    try {
      await dio.delete('/api/v1/medication-diary/${widget.medicineId}');

      if (!mounted) return;

      Navigator.pop(context, true);
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  Future<void> pickTime() async {
    if (!isEditing) return;

    final picked = await showTimePicker(
      context: context,
      initialTime: selectedTime,
    );

    if (picked != null) {
      setState(() {
        selectedTime = picked;
      });
    }
  }

  @override
  void initState() {
    super.initState();

    fetchMedicationDiaryDetail();
  }

  @override
  void dispose() {
    medicineNameController.dispose();

    dosageController.dispose();

    memoController.dispose();

    super.dispose();
  }

  String _formatDate(DateTime dt) {
    String y = dt.year.toString();

    String m = dt.month.toString().padLeft(2, '0');

    String d = dt.day.toString().padLeft(2, '0');

    return '$y.$m.$d';
  }

  @override
  Widget build(BuildContext context) {
    if (isLoading) {
      return Scaffold(
        backgroundColor: AppColors.pptBackground,
        body: Center(
          child: CircularProgressIndicator(
            color: AppColors.pptMain,
            strokeWidth: 3,
          ),
        ),
      );
    }

    return Scaffold(
      appBar: AppBar(
        backgroundColor: AppColors.pptBackground,
        title: const Text('복용 일지 상세'),

        actions: [
          TextButton(
            onPressed: () {
              if (isEditing) {
                updateMedicationDiary();
              } else {
                setState(() {
                  isEditing = true;
                });
              }
            },

            child: Text(
              isEditing ? '저장' : '수정',
              style: TextStyle(color: AppColors.pptMain),
            ),
          ),
        ],
      ),

      body: Container(
        color: AppColors.pptBackground,
        child: SafeArea(
          child: Column(
            children: [
              Expanded(
                child: SingleChildScrollView(
                  padding: const EdgeInsets.all(24),

                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,

                    children: [
                      const Text(
                        '복용 날짜',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                        ),
                      ),

                      const SizedBox(height: 12),

                      Text(
                        _formatDate(selectedDate),
                        style: const TextStyle(fontSize: 16),
                      ),

                      const SizedBox(height: 40),

                      RecordTimePicker(
                        title: '복용 시간',
                        selectedTime: selectedTime,
                        onPressed: pickTime,
                      ),

                      const SizedBox(height: 40),

                      const Text(
                        '복용 약물',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                        ),
                      ),

                      const SizedBox(height: 12),

                      TextField(
                        enabled: isEditing,

                        controller: medicineNameController,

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

                      const SizedBox(height: 40),

                      const Text(
                        '복용 용량',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                        ),
                      ),

                      const SizedBox(height: 12),

                      Row(
                        crossAxisAlignment: CrossAxisAlignment.center,

                        children: [
                          Expanded(
                            flex: 2,

                            child: TextField(
                              enabled: isEditing,

                              controller: dosageController,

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
                              ),
                            ),
                          ),

                          const SizedBox(width: 10),

                          Expanded(
                            flex: 1,

                            child: SizedBox(
                              height: 50,

                              child: CupertinoPicker(
                                itemExtent: 30,

                                scrollController: FixedExtentScrollController(
                                  initialItem: selectedUnitIndex,
                                ),

                                onSelectedItemChanged: isEditing
                                    ? (int index) {
                                        setState(() {
                                          selectedUnitIndex = index;
                                        });
                                      }
                                    : (_) {},

                                children: units
                                    .map(
                                      (unit) => Center(
                                        child: Text(
                                          unit,
                                          style: const TextStyle(fontSize: 18),
                                        ),
                                      ),
                                    )
                                    .toList(),
                              ),
                            ),
                          ),
                        ],
                      ),

                      const SizedBox(height: 40),

                      const Text(
                        '메모',
                        style: TextStyle(
                          fontSize: 18,
                          fontWeight: FontWeight.bold,
                        ),
                      ),

                      const SizedBox(height: 12),

                      TextField(
                        enabled: isEditing,

                        controller: memoController,

                        minLines: 4,
                        maxLines: 10,

                        decoration: const InputDecoration(
                          hintText: "빈 칸으로 두셔도 됩니다.",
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

                  child: FilledButton(
                    style: FilledButton.styleFrom(
                      backgroundColor: AppColors.logoRed,
                    ),

                    onPressed: () async {
                      final result = await showDialog<bool>(
                        context: context,

                        builder: (context) {
                          return AlertDialog(
                            backgroundColor: AppColors.pptBackground,
                            title: const Text('삭제하시겠습니까?'),

                            content: const Text('삭제 후 복구할 수 없습니다.'),

                            actions: [
                              TextButton(
                                onPressed: () {
                                  Navigator.pop(context, false);
                                },

                                child: const Text(
                                  '취소',
                                  style: TextStyle(color: AppColors.pptMain),
                                ),
                              ),

                              FilledButton(
                                style: FilledButton.styleFrom(
                                  backgroundColor: AppColors.logoRed,
                                ),
                                onPressed: () {
                                  Navigator.pop(context, true);
                                },

                                child: const Text('삭제'),
                              ),
                            ],
                          );
                        },
                      );

                      if (result == true) {
                        deleteMedicationDiary();
                      }
                    },

                    child: const Text('삭제'),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
