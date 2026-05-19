import 'package:caredio_frontend/features/auth/auth_service.dart';
import 'package:caredio_frontend/features/patient/csv_upload/widgets/graph.dart';
import 'package:caredio_frontend/features/patient/layout/AppPageLayout.dart';
import 'package:caredio_frontend/features/patient/model/csv_upload_model.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:dio/dio.dart';
import 'dart:io';
import 'dart:convert';
import 'package:crypto/crypto.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:file_picker/file_picker.dart';
import 'dart:async';

class CsvUploadScreen extends StatefulWidget {
  const CsvUploadScreen({super.key});

  @override
  State<CsvUploadScreen> createState() => _CsvUploadScreenState();
}

class _CsvUploadScreenState extends State<CsvUploadScreen> {
  bool isStarted = false;
  String? selectedFileName;
  String? _selectedFilePath; // 선택된 파일의 경로를 저장
  double uploadProgress = 0.0;
  bool _isPickingFile = false;
  String remainingTimeText = "계산 중..."; // 남은 시간 텍스트
  DateTime? startTime; // 시작 시간 기록용
  Timer? _sessionPollingTimer;

  List<EcgData> myChartData = [];
  // 1. 파일 선택 로직 (업로드 하지 않음)
  Future<void> _pickFile() async {
    if (_isPickingFile) return;

    setState(() => _isPickingFile = true);

    try {
      final result = await FilePicker.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['csv', 'txt'],
      );

      if (result != null && result.files.single.path != null) {
        setState(() {
          selectedFileName = result.files.single.name;
          _selectedFilePath = result.files.single.path;
        });
      }
    } catch (e) {
      print('파일 선택 중 에러: $e');
    } finally {
      if (mounted) setState(() => _isPickingFile = false);
    }
  }

  final DateTime sessionStartTime = DateTime.now().toUtc();

  // 2. 실제 업로드 및 스트리밍 로직 (START 버튼 클릭 시 호출)
  Future<void> _startDataStreaming() async {
    if (_selectedFilePath == null) return;

    setState(() {
      isStarted = true;
      uploadProgress = 0.0;
      myChartData.clear();
      startTime = DateTime.now();
      remainingTimeText = "세션 생성 중..."; // 준비 상태 표시
    });

    int? sessionId;
    int lastSentSeq = -1;
    const chunkSize = 2500;

    try {
      // ✅ await 추가, 중복 dio.post 제거
      sessionId = await _createSessionWithRetry();

      final file = File(_selectedFilePath!);
      final lines = await file.readAsLines();

      final parsed = lines
          .asMap()
          .entries
          .where((e) => double.tryParse(e.value.trim()) != null)
          .map(
            (e) => EcgData(index: e.key, value: double.parse(e.value.trim())),
          )
          .toList();

      final totalChunks = (lines.length / chunkSize).ceil();

      for (int seq = 0; seq < totalChunks; seq++) {
        if (!isStarted) break;

        if (seq > 0) {
          final elapsed = DateTime.now().difference(startTime!);
          final timePerChunk = elapsed.inMilliseconds / seq;
          final remainingChunks = totalChunks - seq;
          final remainingMs = (timePerChunk * remainingChunks).toInt();
          final duration = Duration(milliseconds: remainingMs);
          setState(() {
            remainingTimeText = duration.inMinutes > 0
                ? "약 ${duration.inMinutes}분 ${duration.inSeconds % 60}초 남음"
                : "약 ${duration.inSeconds}초 남음";
          });
        }

        setState(() {
          uploadProgress = (seq + 1) / totalChunks;
        });

        final startIdx = seq * chunkSize;
        final endIdx = (startIdx + chunkSize).clamp(0, lines.length) as int;
        if (startIdx >= lines.length) break;

        setState(() {
          final graphEnd =
              (startIdx + chunkSize).clamp(0, parsed.length) as int;
          final graphStart = (graphEnd - 500).clamp(0, graphEnd) as int;
          myChartData = parsed.sublist(graphStart, graphEnd);
        });

        final chunkCsv = lines.sublist(startIdx, endIdx).join('\n');
        final bytes = utf8.encode(chunkCsv);
        final hash = sha256.convert(bytes).toString();

        final formData = FormData.fromMap({
          'session_id': sessionId,
          'seq_no': seq,
          'start_at': sessionStartTime
              .add(Duration(seconds: seq * 10))
              .toIso8601String(),
          'duration': 10,
          'file': await MultipartFile.fromBytes(
            bytes,
            filename: 'chunk_$seq.csv',
          ),
          'hash': hash,
          'send_time': DateTime.now().toUtc().toIso8601String(),
        });

        await dio.post('/api/v1/session/send', data: formData);
        lastSentSeq = seq;

        await Future.delayed(const Duration(milliseconds: 1500));
      }
    } catch (e) {
      print('업로드 중 에러 발생: $e');
      setState(() => isStarted = false);
      if (!mounted) return;

      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text(
            e.toString().contains('timeout')
                ? '업로드 중 오류가 발생했습니다.'
                : '이전 세션 종료가 지연되고 있습니다.\n잠시 후 다시 시도해주세요.',
          ),
          duration: const Duration(seconds: 4),
        ),
      );
    } finally {
      if (sessionId != null) {
        try {
          await dio.post(
            '/api/v1/session/finish',
            data: {
              'session_id': sessionId,
              'final_seq_no': lastSentSeq < 0 ? 0 : lastSentSeq,
            },
          );
          print("세션 종료 완료 (마지막 seq: $lastSentSeq)");
        } catch (e) {
          print("세션 종료 중 에러: $e");
        }
      }

      setState(() {
        uploadProgress = isStarted ? 1.0 : uploadProgress;
        remainingTimeText = isStarted ? "완료" : "중단됨";
        isStarted = false;
      });
    }
  }

  Future<int> _createSessionWithRetry() async {
    const maxRetry = 15;

    for (int i = 0; i < maxRetry; i++) {
      if (!mounted) {
        throw Exception('위젯이 dispose 됨');
      }

      setState(() {
        remainingTimeText = '세션 생성 중... (${i + 1}/$maxRetry)';
      });

      final response = await dio.post(
        '/api/v1/session/start',
        data: {'patient_id': AuthService.currentUser?.id, 'fs': 250},
        options: Options(
          validateStatus: (s) => s == 200 || s == 202 || s == 409,
        ),
      );

      if (response.statusCode == 200) {
        setState(() {
          remainingTimeText = '세션 생성 완료';
        });

        return response.data['session_id'];
      }

      if (response.statusCode == 202) {
        final retryAfter =
            response.headers.value('retry-after') ??
            response.data['data']?['retry_after_sec']?.toString() ??
            '2';

        setState(() {
          remainingTimeText =
              '이전 세션 종료 중...\n${retryAfter}초 후 자동 재시도 (${i + 1}/$maxRetry)';
        });

        await Future.delayed(Duration(seconds: int.parse(retryAfter)));

        continue;
      }

      if (response.statusCode == 409) {
        setState(() {
          remainingTimeText =
              '다른 요청 처리 중...\n잠시 후 다시 시도합니다 (${i + 1}/$maxRetry)';
        });

        await Future.delayed(const Duration(seconds: 1));
      }
    }

    throw Exception('이전 세션 종료가 지연되고 있습니다.\n잠시 후 다시 시도해주세요.');
  }

  void _startSessionPolling() {
    _sessionPollingTimer?.cancel();

    _sessionPollingTimer = Timer.periodic(const Duration(seconds: 2), (
      _,
    ) async {
      if (isStarted) return;

      try {
        final response = await dio.get('/api/v1/session/current');
        final data = response.data['data'];

        if (!mounted) return;

        if (data == null) {
          print('세션 없음');
          setState(() {
            remainingTimeText = '세션 없음';
            uploadProgress = 0.0;
          });
          return;
        }

        print('현재 세션 있음: ${data['session_id']}');
      } catch (e) {
        print('polling error: $e');
      }
    });
  }

  @override
  void initState() {
    super.initState();
    _startSessionPolling();
  }

  @override
  void dispose() {
    _sessionPollingTimer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AppPageLayout(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (isStarted) ...[
            // --- 진행 중 UI ---
            Center(
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.symmetric(vertical: 20),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: AppColors.pptSoftBlue),
                ),
                child: Column(
                  children: [
                    Text(selectedFileName ?? "알 수 없는 파일"), // 실제 파일명 표시
                    const SizedBox(height: 20),
                    Stack(
                      alignment: Alignment.center,
                      children: [
                        SizedBox(
                          width: 140,
                          height: 140,
                          child: CircularProgressIndicator(
                            value: uploadProgress, // 진행률 연동
                            strokeWidth: 10.0,
                            backgroundColor: Colors.grey[200],
                            color: AppColors.pptMain,
                          ),
                        ),
                        Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            const Icon(
                              Icons.favorite,
                              color: AppColors.pptMain,
                              size: 28,
                            ),
                            const SizedBox(height: 4),
                            Text(
                              '${(uploadProgress * 100).toInt()}%', // % 텍스트 연동
                              style: const TextStyle(
                                fontSize: 24,
                                fontWeight: FontWeight.w400,
                              ),
                            ),
                          ],
                        ),
                      ],
                    ),
                    const SizedBox(height: 20),
                    const Text(
                      "파일 서버 전송 중",
                      style: TextStyle(fontSize: 14, color: Color(0xFF6B7280)),
                    ),
                    const SizedBox(height: 4), // 약간의 간격
                    Text(
                      '남은 시간 : $remainingTimeText', // 실시간으로 계산된 시간 표시
                      style: const TextStyle(
                        fontSize: 13,
                        color: AppColors.pptMain, // 강조색 사용
                        fontWeight: FontWeight.w500,
                      ),
                    ),
                  ],
                ),
              ),
            ),

            // STOP 버튼 클릭 시 setState(() => isStarted = false) 처리 포함됨
            const SizedBox(height: 20),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: Colors.white,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.pptSoftBlue),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    "실시간 ECG 데이터", // 문구 수정
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.bold,
                      color: Color(0xFF111827),
                    ),
                  ),
                  const SizedBox(height: 16),
                  EcgGraph(data: myChartData),
                ],
              ),
            ),
            const SizedBox(height: 24),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: OutlinedButton.icon(
                onPressed: () {
                  showDialog(
                    context: context,
                    builder: (BuildContext context) {
                      return AlertDialog(
                        backgroundColor: AppColors.pptBackground,
                        title: const Text("중단 확인"),
                        content: const Text(
                          "아직 전송 중인 데이터가 있습니다.\n전송되지 않은 일부 데이터 손실될 수 있습니다.\n지금 중단하시겠습니까?",
                        ),
                        actions: [
                          TextButton(
                            onPressed: () =>
                                Navigator.pop(context), // 취소: 알림창만 닫기
                            child: const Text(
                              "취소",
                              style: TextStyle(color: AppColors.pptMain),
                            ),
                          ),
                          TextButton(
                            onPressed: () async {
                              setState(() {
                                isStarted = false;
                                uploadProgress = 0.0;
                              });

                              Navigator.pop(context);
                            },
                            child: const Text(
                              "중단하기",
                              style: TextStyle(color: AppColors.logoRed),
                            ),
                          ),
                        ],
                      );
                    },
                  );
                },
                icon: const Icon(Icons.stop),
                label: const Text("STOP", style: TextStyle(fontSize: 16)),
                style: OutlinedButton.styleFrom(
                  foregroundColor: AppColors.logoRed,
                  side: const BorderSide(color: AppColors.logoRed),
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
              ),
            ),
          ] else ...[
            // --- 대기 중 UI ---
            AspectRatio(
              aspectRatio: 1 / 1,
              child: InkWell(
                onTap: _pickFile, // 클릭 시 파일만 선택
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.pptSoftBlue),
                  ),
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    children: [
                      Container(
                        padding: const EdgeInsets.all(12),
                        decoration: const BoxDecoration(
                          color: AppColors.pptMain,
                          shape: BoxShape.circle,
                        ),
                        child: const Icon(
                          Icons.upload_file,
                          size: 28,
                          color: AppColors.pptBackground,
                        ),
                      ),
                      const SizedBox(height: 12),
                      const Text(
                        "CSV 파일 선택",
                        style: TextStyle(
                          fontSize: 16,
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                      const SizedBox(height: 6),
                      Text(
                        selectedFileName ?? "선택된 파일 없음",
                        style: TextStyle(fontSize: 13, color: Colors.grey[600]),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            const SizedBox(height: 24),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: ElevatedButton.icon(
                onPressed: () {
                  if (selectedFileName == null) {
                    ScaffoldMessenger.of(context).showSnackBar(
                      const SnackBar(content: Text("먼저 파일을 선택해주세요.")),
                    );
                    return;
                  }
                  _startDataStreaming(); // 여기서 API 실행 시작
                },
                icon: const Icon(Icons.play_arrow),
                label: const Text("START", style: TextStyle(fontSize: 16)),
                style: ElevatedButton.styleFrom(
                  backgroundColor: AppColors.pptMain,
                  foregroundColor: Colors.white,
                  shape: RoundedRectangleBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                  elevation: 0,
                ),
              ),
            ),
          ],
          const SizedBox(height: 40),
        ],
      ),
    );
  }
}
