import 'dart:io';
import 'package:caredio_frontend/features/patient/layout/app_page_layout.dart';
import 'package:caredio_frontend/features/patient/record/models/diary_model.dart';
import 'package:caredio_frontend/features/patient/record/widgets/record_date_picker.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:pdf/pdf.dart';
import 'package:pdf/widgets.dart' as pw;
import 'package:printing/printing.dart';
import 'dart:convert';
import 'dart:developer' as dev;
import 'package:path_provider/path_provider.dart';

class RecordScreen extends StatefulWidget {
  const RecordScreen({super.key});

  @override
  State<RecordScreen> createState() => _RecordScreenState();
}

class _RecordScreenState extends State<RecordScreen> {
  bool isOpen = false;
  // 실제 데이터가 있는지 여부를 관리할 변수
  bool isrecord = false;
  List<DiaryEntry> diaryEntries = []; // 파싱된 데이터를 담을 리스트

  final DateTime today = DateTime.now();

  DateTime selectedDate = DateTime.now();

  bool isGeneratingPdf = false;

  Widget _buildFab() {
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        if (isOpen) ...[
          FloatingActionButton.extended(
            heroTag: 'seizure',
            backgroundColor: AppColors.pptBackground,
            onPressed: () => context.push('/seizure-log/datetime'),
            icon: const Icon(Icons.bolt, color: AppColors.pptMain),
            label: const Text('발작', style: TextStyle(color: AppColors.pptMain)),
          ),
          const SizedBox(height: 12),
          FloatingActionButton.extended(
            heroTag: 'medicine',
            backgroundColor: AppColors.pptBackground,
            onPressed: () => context.push('/medication-log'),
            icon: const Icon(Icons.medication, color: AppColors.pptMain),
            label: const Text('약물', style: TextStyle(color: AppColors.pptMain)),
          ),
          const SizedBox(height: 16),
        ],
        SizedBox(
          width: 80,
          height: 80,
          child: FloatingActionButton(
            backgroundColor: AppColors.pptMain,
            elevation: 2,
            shape: const CircleBorder(),
            onPressed: () => setState(() => isOpen = !isOpen),
            child: Icon(
              isOpen ? Icons.close : Icons.add,
              size: 40,
              color: Colors.white,
            ),
          ),
        ),
      ],
    );
  }

  Future<void> fetchDiaryEntries() async {
    final String year = selectedDate.year.toString();
    final String month = selectedDate.month.toString().padLeft(2, '0');
    final String day = selectedDate.day.toString().padLeft(2, '0');
    final String formattedDate = "$year-$month-$day";

    try {
      final response = await dio.get(
        '/api/v1/diary/search',
        queryParameters: {'date': formattedDate},
      );

      if (response.statusCode == 200) {
        final data = response.data['data'];
        final List<DiaryEntry> fetchedList = [];

        // 1. 발작(seizureDiaries) 데이터 파싱
        for (var item in data['seizureDiaries']) {
          DateTime startAt = DateTime.parse(
            item['start_at'],
          ).add(const Duration(hours: 9));

          fetchedList.add(
            DiaryEntry(
              id: item['seizureDiary_id'],

              diaryType: 'seizure',

              time:
                  "${startAt.hour.toString().padLeft(2, '0')}:${startAt.minute.toString().padLeft(2, '0')}",

              type: '발작',

              icon: Icons.bolt,
            ),
          );
        }

        for (var item in data['medicines']) {
          DateTime takenAt = DateTime.parse(
            item['taken_at'],
          ).add(const Duration(hours: 9));

          fetchedList.add(
            DiaryEntry(
              id: item['medicineDiary_id'],

              diaryType: 'medicine',

              time:
                  "${takenAt.hour.toString().padLeft(2, '0')}:${takenAt.minute.toString().padLeft(2, '0')}",

              type: '약물',

              icon: Icons.medication,
            ),
          );
        }

        setState(() {
          diaryEntries = fetchedList;
          isrecord = diaryEntries.isNotEmpty;
        });
      }
    } on DioException catch (e) {
      debugPrint('Dio Error: ${e.message}');
    } catch (e) {
      debugPrint('Unexpected Error: $e');
    }
  }

  void printFullLog(String text) {
    final pattern = RegExp('.{1,800}'); // 800자 단위로 자름
    pattern.allMatches(text).forEach((match) => debugPrint(match.group(0)));
  }

  Future<void> _generateAndPrintPdf() async {
    if (isGeneratingPdf) return;

    setState(() {
      isGeneratingPdf = true;
    });

    try {
      final int year = selectedDate.year;
      final int month = selectedDate.month;

      final res = await dio.get(
        '/api/v1/diary/search/monthly',
        queryParameters: {'year': year, 'month': month},
      );

      final data = res.data['data'];
      final List items = data['items'];

      // 전체 데이터 로그 출력 (필요 시)
      printFullLog("전체 데이터: ${jsonEncode(res.data)}");

      final pdf = pw.Document();
      final font = await PdfGoogleFonts.nanumGothicRegular();
      final boldFont = await PdfGoogleFonts.nanumGothicBold();

      pdf.addPage(
        pw.MultiPage(
          pageFormat: PdfPageFormat.a4,
          margin: const pw.EdgeInsets.all(32),
          build: (pw.Context context) {
            return [
              // 1. 제목
              pw.Header(
                level: 0,
                child: pw.Text(
                  '$year년 $month월 기록 보고서',
                  style: pw.TextStyle(font: boldFont, fontSize: 24),
                ),
              ),
              pw.SizedBox(height: 10),

              // 2. 요약 정보
              pw.Container(
                padding: const pw.EdgeInsets.all(10),
                decoration: pw.BoxDecoration(
                  color: PdfColors.grey100,
                  borderRadius: pw.BorderRadius.circular(8),
                ),
                child: pw.Row(
                  children: [
                    pw.Text('총 기록 건수: ', style: pw.TextStyle(font: font)),
                    pw.Text(
                      '${data['total']}건',
                      style: pw.TextStyle(font: boldFont),
                    ),
                  ],
                ),
              ),
              pw.SizedBox(height: 20),

              // 3. 데이터 테이블 (중복 제거 및 괄호 정리 완료)
              pw.TableHelper.fromTextArray(
                context: context,
                headers: ['날짜', '시간', '구분', '상세 기록'],
                headerStyle: pw.TextStyle(
                  font: boldFont,
                  color: PdfColors.white,
                ),
                headerDecoration: const pw.BoxDecoration(
                  color: PdfColors.blueGrey800,
                ),
                cellStyle: pw.TextStyle(font: font, fontSize: 9),
                cellAlignment: pw.Alignment.centerLeft,
                columnWidths: {
                  0: const pw.FixedColumnWidth(40), // 날짜
                  1: const pw.FixedColumnWidth(45), // 시간
                  2: const pw.FixedColumnWidth(40), // 구분
                  3: const pw.FlexColumnWidth(), // 상세 기록 (가장 넓게)
                },
                data: items.map((item) {
                  final dateTime = DateTime.parse(
                    item['occurred_at'],
                  ).add(const Duration(hours: 9));

                  final dateStr = "${dateTime.month}/${dateTime.day}";
                  final timeStr =
                      "${dateTime.hour.toString().padLeft(2, '0')}:${dateTime.minute.toString().padLeft(2, '0')}";

                  if (item['diary_type'] == 'medicine') {
                    final m = item['medicine'];
                    return [
                      dateStr,
                      timeStr,
                      '약물',
                      "${m['medicine_name']} / ${m['dosage']}${m['unit']} 복용",
                    ];
                  } else {
                    final s = item['seizure'];
                    final String category = s['category'] ?? '미지정';
                    final String intensity = s['intensity'] == 'MILD'
                        ? '경미'
                        : s['intensity'];
                    final int duration = s['duration_sec'] ?? 0;
                    final String trigger = s['trigger'] ?? '없음';
                    final bool warning = s['is_warning'] ?? false;

                    return [
                      dateStr,
                      timeStr,
                      '발작',
                      "유형: $category | 강도: $intensity | 지속시간: $duration초\n"
                          "트리거: $trigger | 전조증상: ${warning ? '있음' : '없음'}",
                    ];
                  }
                }).toList(),
              ),
            ];
          },
        ),
      );

      final bytes = await pdf.save();

      /// 휴대폰 저장
      final dir = await getApplicationDocumentsDirectory();

      final fileName = 'report_${DateTime.now().millisecondsSinceEpoch}.pdf';

      final file = File('${dir.path}/$fileName');

      await file.writeAsBytes(bytes);

      /// Windows 전송

      try {
        final responses = await dio.get('/api/v1/auth/me');

        final patientName = responses.data['username'];

        final fileName = '${patientName}_${year}년_${month}월_레포트.pdf';

        await dio.post(
          'http://192.168.30.157:8080',
          data: Stream.fromIterable([bytes]),
          options: Options(
            headers: {
              'Content-Type': 'application/pdf',
              'X-File-Name': Uri.encodeComponent(fileName),
            },
          ),
        );

        dev.log('전송 완료');
      } catch (e) {
        dev.log('전송 실패: $e');
      }
    } catch (e) {
      debugPrint('PDF 생성 중 오류 발생: $e');
    } finally {
      if (mounted) {
        setState(() {
          isGeneratingPdf = false;
        });
      }
    }
  }

  @override
  void initState() {
    super.initState();
    selectedDate = today;

    fetchDiaryEntries();
  }

  @override
  Widget build(BuildContext context) {
    final days = List.generate(7, (index) {
      final base = selectedDate.subtract(const Duration(days: 5));
      return base.add(Duration(days: index));
    });

    return AppPageLayout(
      floatingActionButton: _buildFab(),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              GestureDetector(
                onTap: () async {
                  final picked = await showDialog<DateTime>(
                    context: context,
                    builder: (context) {
                      return Dialog(
                        backgroundColor: AppColors.pptBackground,
                        child: RecordDatePicker(
                          selectedDate: selectedDate,
                          onDateChanged: (date) {
                            Navigator.pop(context, date);
                          },
                        ),
                      );
                    },
                  );

                  if (picked != null) {
                    setState(() {
                      selectedDate = picked;
                    });
                    fetchDiaryEntries();
                  }
                },
                child: Text(
                  '< ${selectedDate.year}년 ${selectedDate.month}월',
                  style: TextStyle(fontSize: 22, fontWeight: FontWeight.w600),
                ),
              ),

              Spacer(),

              GestureDetector(
                onTap: isGeneratingPdf
                    ? null
                    : () {
                        _generateAndPrintPdf();
                      },
                child: Row(
                  children: [
                    if (isGeneratingPdf)
                      const SizedBox(
                        width: 18,
                        height: 18,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    else
                      const Icon(Icons.assessment, size: 28),

                    const SizedBox(width: 6),

                    Text(isGeneratingPdf ? '생성 중...' : '보고서'),
                  ],
                ),
              ),
            ],
          ),

          const SizedBox(height: 24),

          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: days.map((date) {
              final dayName = DateFormat.E('ko_KR').format(date);

              final isFuture = date.isAfter(DateTime.now());
              final isSelected =
                  date.year == selectedDate.year &&
                  date.month == selectedDate.month &&
                  date.day == selectedDate.day;

              return GestureDetector(
                onTap: isFuture
                    ? null
                    : () {
                        setState(() {
                          selectedDate = date;
                        });
                        fetchDiaryEntries();
                      },
                child: Container(
                  width: 42,
                  height: 60,

                  alignment: Alignment.center,
                  child: Column(
                    children: [
                      Text(dayName, style: TextStyle(fontSize: 12)),
                      SizedBox(height: 10),
                      Container(
                        width: 30,
                        height: 30,
                        alignment: Alignment.center,
                        decoration: BoxDecoration(
                          shape: BoxShape.circle,
                          color: isSelected
                              ? AppColors.pptMain
                              : Colors.transparent,
                        ),
                        child: Text(
                          '${date.day}',
                          style: TextStyle(
                            fontSize: 16,
                            fontWeight: FontWeight.bold,
                            color: isFuture
                                ? Colors.grey.shade400
                                : isSelected
                                ? Colors.white
                                : Colors.black,
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
              );
            }).toList(),
          ),

          const SizedBox(height: 24),

          if (isrecord) ...[
            Column(
              children: diaryEntries.map((entry) {
                return GestureDetector(
                  onTap: () async {
                    if (entry.diaryType == 'seizure') {
                      final deletedSeizure = await context.push(
                        '/diary/seizure/${entry.id}',
                      );

                      if (deletedSeizure == true) {
                        fetchDiaryEntries();
                      }
                    }

                    if (entry.diaryType == 'medicine') {
                      if (!context.mounted) return;
                      final deletedMedicine = await context.push(
                        '/diary/medicine/${entry.id}',
                      );
                      if (deletedMedicine == true) {
                        fetchDiaryEntries();
                      }
                    }
                  },
                  child: Padding(
                    padding: const EdgeInsets.only(bottom: 12.0),
                    child: Container(
                      padding: const EdgeInsets.all(20.0),
                      decoration: BoxDecoration(
                        color: AppColors.pptBackground,
                        borderRadius: BorderRadius.circular(12.0),
                        border: Border.all(color: AppColors.pptSoftBlue),
                      ),
                      child: Row(
                        children: [
                          Text(
                            entry.time,
                            style: const TextStyle(fontWeight: FontWeight.w500),
                          ),
                          const SizedBox(width: 10),
                          Text(
                            entry.type,
                            style: const TextStyle(fontWeight: FontWeight.bold),
                          ),
                          const Spacer(),
                          Icon(entry.icon, color: AppColors.pptMain),
                        ],
                      ),
                    ),
                  ),
                );
              }).toList(),
            ),
          ] else ...[
            const Center(
              child: Padding(
                padding: EdgeInsets.only(top: 40),
                child: Text(
                  '기록된 데이터가 없습니다.',
                  style: TextStyle(color: Colors.grey),
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
