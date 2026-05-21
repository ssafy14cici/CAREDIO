import 'package:caredio_frontend/core/contants/seizure_constants.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:caredio_frontend/core/mappers/seizure_mapper.dart';

class SeizureDiaryEntryDetailScreen extends StatefulWidget {
  final int seizureId;
  const SeizureDiaryEntryDetailScreen({super.key, required this.seizureId});

  @override
  State<SeizureDiaryEntryDetailScreen> createState() =>
      _SeizureDiaryEntryDetailScreenState();
}

class _SeizureDiaryEntryDetailScreenState
    extends State<SeizureDiaryEntryDetailScreen> {
  bool isLoading = true;

  bool isEditing = false;

  Map<String, dynamic>? seizureDiary;

  final TextEditingController durationController = TextEditingController();

  final TextEditingController contentController = TextEditingController();

  String selectedCategory = 'UNKNOWN';

  String selectedIntensity = 'UNCERTAIN';

  String selectedSeizureType = '';

  final Set<String> selectedTriggers = {};

  Future<void> fetchSeizureDiaryDetail() async {
    try {
      final response = await dio.get(
        '/api/v1/seizure-diaries/${widget.seizureId}',
      );

      final data = response.data['data'];

      seizureDiary = data;

      durationController.text = data['duration_sec'].toString();

      contentController.text = data['content'] ?? '';

      selectedCategory = SeizureMapper.categoryFromApi(data['category']);

      selectedIntensity = SeizureMapper.intensityFromApi(data['intensity']);

      selectedSeizureType = data['seizure_type'] ?? '';

      final triggerString = data['trigger'] ?? '';

      if (triggerString.isNotEmpty) {
        selectedTriggers.addAll(triggerString.split(','));
      }

      setState(() {
        isLoading = false;
      });
    } on DioException catch (e) {
      debugPrint('Dio Error: ${e.message}');
    } catch (e) {
      debugPrint('Unexpected Error: $e');
    }
  }

  Future<void> updateSeizureDiary() async {
    try {
      await dio.patch(
        '/api/v1/seizure-diaries/${seizureDiary!['id']}',
        data: {
          "duration_sec": int.tryParse(durationController.text),

          "category": SeizureMapper.categoryToApi(selectedCategory),

          "seizure_type": selectedSeizureType,

          "intensity": SeizureMapper.intensityToApi(selectedIntensity),

          "trigger": selectedTriggers.join(','),

          "content": contentController.text,
        },
      );

      setState(() {
        isEditing = false;
      });
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  Future<void> deleteSeizureDiary() async {
    try {
      await dio.delete('/api/v1/seizure-diaries/${seizureDiary!['id']}');

      if (!mounted) return;

      Navigator.pop(context, true);
    } catch (e) {
      debugPrint(e.toString());
    }
  }

  @override
  void initState() {
    super.initState();

    fetchSeizureDiaryDetail();
  }

  @override
  void dispose() {
    durationController.dispose();
    contentController.dispose();

    super.dispose();
  }

  String _formatDateTime(DateTime dt) {
    String y = dt.year.toString();
    // padLeft(2, '0')는 1글자일 때 앞에 0을 붙여줍니다.
    String m = dt.month.toString().padLeft(2, '0');
    String d = dt.day.toString().padLeft(2, '0');
    String h = dt.hour.toString().padLeft(2, '0');
    String min = dt.minute.toString().padLeft(2, '0');

    return '$y.$m.$d $h:$min';
  }

  Widget buildSectionTitle(String title) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),

      child: Text(
        title,
        style: const TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
      ),
    );
  }

  Widget buildChip({
    required String label,
    required bool selected,
    required VoidCallback? onTap,
  }) {
    return GestureDetector(
      onTap: onTap,

      child: AnimatedContainer(
        duration: const Duration(milliseconds: 180),

        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),

        decoration: BoxDecoration(
          color: selected ? AppColors.pptBackground : Colors.white,

          borderRadius: BorderRadius.circular(999),

          border: Border.all(
            color: selected ? AppColors.pptSoftBlue : Colors.grey.shade300,

            width: 2,
          ),
        ),

        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text(
              label,
              style: TextStyle(
                fontWeight: FontWeight.w600,

                color: selected ? AppColors.pptMain : Colors.black,
              ),
            ),

            if (selected) ...[
              const SizedBox(width: 8),

              Icon(Icons.check_circle, size: 18, color: AppColors.pptMain),
            ],
          ],
        ),
      ),
    );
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

    final startAt = DateTime.parse(seizureDiary!['start_at']);

    return Scaffold(
      appBar: AppBar(
        title: const Text('발작 일지 상세'),
        backgroundColor: AppColors.pptBackground,
        actions: [
          TextButton(
            onPressed: () {
              if (isEditing) {
                updateSeizureDiary();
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
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),

            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,

              children: [
                buildSectionTitle('발생 시간'),

                Text(
                  _formatDateTime(startAt),
                  style: const TextStyle(fontSize: 16),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('지속 시간'),

                SizedBox(
                  width: 140,

                  child: TextField(
                    enabled: isEditing,

                    controller: durationController,

                    keyboardType: TextInputType.number,

                    decoration: const InputDecoration(
                      border: OutlineInputBorder(),
                      hintText: '초',
                    ),
                  ),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('발작 분류'),

                Wrap(
                  spacing: 12,
                  runSpacing: 12,

                  children:
                      (isEditing
                              ? SeizureConstants.categories
                              : [selectedCategory])
                          .map((category) {
                            return buildChip(
                              label: category,

                              selected: selectedCategory == category,

                              onTap: isEditing
                                  ? () {
                                      setState(() {
                                        selectedCategory = category;
                                      });
                                    }
                                  : null,
                            );
                          })
                          .toList(),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('발작 유형'),

                Wrap(
                  spacing: 12,
                  runSpacing: 12,

                  children:
                      (isEditing
                              ? SeizureConstants.details
                              : [selectedSeizureType])
                          .map((type) {
                            return buildChip(
                              label: type,

                              selected: selectedSeizureType == type,

                              onTap: isEditing
                                  ? () {
                                      setState(() {
                                        selectedSeizureType = type;
                                      });
                                    }
                                  : null,
                            );
                          })
                          .toList(),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('강도'),

                Wrap(
                  spacing: 12,
                  runSpacing: 12,

                  children:
                      (isEditing
                              ? SeizureConstants.intensities
                              : [selectedIntensity])
                          .map((intensity) {
                            return buildChip(
                              label: intensity,

                              selected: selectedIntensity == intensity,

                              onTap: isEditing
                                  ? () {
                                      setState(() {
                                        selectedIntensity = intensity;
                                      });
                                    }
                                  : null,
                            );
                          })
                          .toList(),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('트리거'),

                Wrap(
                  spacing: 12,
                  runSpacing: 12,

                  children:
                      (isEditing
                              ? SeizureConstants.triggers
                              : selectedTriggers.toList())
                          .map((trigger) {
                            final selected = selectedTriggers.contains(trigger);

                            return buildChip(
                              label: trigger,

                              selected: selected,

                              onTap: isEditing
                                  ? () {
                                      setState(() {
                                        if (selected) {
                                          selectedTriggers.remove(trigger);
                                        } else {
                                          selectedTriggers.add(trigger);
                                        }
                                      });
                                    }
                                  : null,
                            );
                          })
                          .toList(),
                ),

                const SizedBox(height: 32),

                buildSectionTitle('설명'),

                TextField(
                  enabled: isEditing,

                  controller: contentController,

                  minLines: 6,
                  maxLines: 10,

                  decoration: InputDecoration(
                    border: OutlineInputBorder(
                      borderRadius: BorderRadius.circular(20),
                    ),
                  ),
                ),

                const SizedBox(height: 40),

                SizedBox(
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
                            title: const Text('삭제하시겠습니까?'),

                            content: const Text('삭제 후 복구할 수 없습니다.'),

                            actions: [
                              TextButton(
                                onPressed: () {
                                  Navigator.pop(context, false);
                                },

                                child: const Text('취소'),
                              ),

                              FilledButton(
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
                        deleteSeizureDiary();
                      }
                    },

                    child: const Text('삭제'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
