import 'dart:async';

import 'package:audioplayers/audioplayers.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';

class HelpScreen extends StatefulWidget {
  const HelpScreen({super.key});

  @override
  State<HelpScreen> createState() => _HelpScreenState();
}

class _HelpScreenState extends State<HelpScreen> {
  static const int maxSeconds = 5;

  final AudioPlayer player = AudioPlayer();

  Timer? timer;

  int seconds = maxSeconds;

  int emergencyContactCount = 0;
  bool isLoadingContacts = true;

  String username = '사용자';

  @override
  void initState() {
    super.initState();

    fetchEmergencyContacts();
    fetchUserInfo();

    requestLocationPermission();
  }

  @override
  void dispose() {
    timer?.cancel();
    player.dispose();

    super.dispose();
  }

  // =========================
  // Timer
  // =========================

  void startTimer() {
    if (timer?.isActive ?? false) return;

    setState(() {
      seconds--;
    });

    timer = Timer.periodic(const Duration(seconds: 1), (t) async {
      if (seconds > 0) {
        setState(() {
          seconds--;
        });
      } else {
        stopTimer();

        await player.play(AssetSource('alarm.mp3'));

        await emergencyContactMsgSend();
      }
    });
  }

  void stopTimer() {
    timer?.cancel();

    player.stop();

    setState(() {});
  }

  void resetTimer() {
    stopTimer();

    setState(() {
      seconds = maxSeconds;
    });
  }

  // =========================
  // API
  // =========================

  Future<void> fetchEmergencyContacts() async {
    try {
      final response = await dio.get('/api/v1/emergency-contacts');

      final items = response.data['data']['items'] ?? [];

      if (!mounted) return;

      setState(() {
        emergencyContactCount = items.length;
        isLoadingContacts = false;
      });
    } catch (e) {
      debugPrint('비상 연락처 조회 실패: $e');

      if (!mounted) return;

      setState(() {
        isLoadingContacts = false;
      });
    }
  }

  Future<void> fetchUserInfo() async {
    try {
      final response = await dio.get('/api/v1/auth/me');

      if (!mounted) return;

      setState(() {
        username = response.data['username'] ?? '사용자';
      });
    } catch (e) {
      debugPrint('유저 정보 조회 실패: $e');
    }
  }

  Future<void> emergencyContactMsgSend() async {
    try {
      final position = await getCurrentLocation();

      final body = {
        "message": "$username님의 응급 상황이 감지되었습니다. 위치와 시간을 확인해주세요.",

        "latitude": position.latitude,
        "longitude": position.longitude,

        "occurred_at": getCurrentIsoTime(),
      };

      await dio.post('/api/v1/emergency-contacts/notify', data: body);

      debugPrint('응급 연락 메시지 전송 완료');
    } catch (e) {
      debugPrint('비상 연락처 메세지 전달 실패: $e');
    }
  }

  // =========================
  // Location
  // =========================

  Future<void> requestLocationPermission() async {
    try {
      bool serviceEnabled = await Geolocator.isLocationServiceEnabled();

      if (!serviceEnabled) {
        debugPrint('위치 서비스 비활성화');

        return;
      }

      LocationPermission permission = await Geolocator.checkPermission();

      if (permission == LocationPermission.denied) {
        permission = await Geolocator.requestPermission();
      }

      debugPrint('위치 권한 상태: $permission');
    } catch (e) {
      debugPrint('위치 권한 요청 실패: $e');
    }
  }

  Future<Position> getCurrentLocation() async {
    LocationPermission permission = await Geolocator.checkPermission();

    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      throw Exception('위치 권한 없음');
    }

    return Geolocator.getCurrentPosition();
  }

  // =========================
  // Utils
  // =========================

  String getCurrentIsoTime() {
    final now = DateTime.now().toLocal();

    final offset = now.timeZoneOffset;

    final sign = offset.isNegative ? '-' : '+';

    final hours = offset.inHours.abs().toString().padLeft(2, '0');

    final minutes = (offset.inMinutes.abs() % 60).toString().padLeft(2, '0');

    return '${now.toIso8601String().split('.').first}$sign$hours:$minutes';
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      color: AppColors.pptBackground,
      child: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Spacer(flex: 2),
            // 메인 원형 버튼 및 프로그레스 바
            Stack(
              alignment: Alignment.center,
              children: [
                // 테두리 프로그레스 바
                SizedBox(
                  width: 180,
                  height: 180,
                  child: CircularProgressIndicator(
                    value: seconds / maxSeconds, // 시간에 따라 줄어듦
                    strokeWidth: 8,
                    backgroundColor: Colors.grey[200],
                    valueColor: const AlwaysStoppedAnimation<Color>(
                      AppColors.pptMain,
                    ),
                  ),
                ),
                // 중앙 보라색 버튼
                GestureDetector(
                  onTap: startTimer,
                  child: Container(
                    width: 150,
                    height: 150,
                    decoration: const BoxDecoration(
                      color: AppColors.pptMain,
                      shape: BoxShape.circle,
                      boxShadow: [
                        BoxShadow(
                          color: Colors.black26,
                          blurRadius: 10,
                          offset: Offset(0, 4),
                        ),
                      ],
                    ),
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Text(
                          '경고',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 24,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                        const SizedBox(height: 5),
                        Text(
                          '$seconds초',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 20,
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
            if (seconds < maxSeconds) ...[
              const SizedBox(height: 50),
              if (seconds != 0) ...[
                // 멈춤 버튼
                SizedBox(
                  width: 150,
                  child: ElevatedButton(
                    onPressed: stopTimer,
                    style: ElevatedButton.styleFrom(
                      backgroundColor: AppColors.pptMain,
                      foregroundColor: Colors.white,
                    ),
                    child: const Text('멈춤'),
                  ),
                ),
                const SizedBox(height: 10),
              ],

              // 리셋 버튼
              SizedBox(
                width: 150,
                child: OutlinedButton(
                  onPressed: resetTimer,
                  style: OutlinedButton.styleFrom(
                    foregroundColor: AppColors.pptMain,
                  ),
                  child: const Text('초기화'),
                ),
              ),
            ],
            if (!isLoadingContacts && emergencyContactCount < 2)
              const Spacer(flex: 1)
            else
              const Spacer(flex: 2),
            // 경고 문구 영역
            if (!isLoadingContacts && emergencyContactCount < 2)
              Padding(
                padding: const EdgeInsets.symmetric(
                  horizontal: 20,
                  vertical: 10,
                ),
                child: Container(
                  // 높이를 고정(height: 100 등)하지 마세요!
                  width: double.infinity,
                  padding: const EdgeInsets.all(15),
                  decoration: BoxDecoration(
                    color: Colors.amber.shade50,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: Colors.amber.shade200),
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min, // 내용물만큼만 늘어나게
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            Icons.warning_amber_rounded,
                            color: Colors.amber.shade800,
                          ),
                          const SizedBox(width: 8),
                          // 글자가 길어지면 다음 줄로 넘어가도록 Flexible/Expanded 사용
                          const Expanded(
                            child: Text(
                              '설정에서 응급 연락처를 추가하십시오.',
                              style: TextStyle(
                                fontWeight: FontWeight.bold,
                                fontSize: 15,
                              ),
                              softWrap: true, // 줄바꿈 허용
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      const Text(
                        '안전을 위해 적어도 2개의 연락처를 추가해야 합니다.',
                        style: TextStyle(fontSize: 13, color: Colors.black54),
                        softWrap: true,
                      ),
                    ],
                  ),
                ),
              ),
          ],
        ),
      ),
    );
  }
}
