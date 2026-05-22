import 'package:caredio_frontend/features/patient/layout/app_page_layout.dart';
import 'package:caredio_frontend/features/patient/setting/widgets/setting_info_box.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:flutter/material.dart';
import 'dart:ui';
import 'package:go_router/go_router.dart';
import '/theme/app_colors.dart';
import 'package:caredio_frontend/features/auth/auth_service.dart';

class SettingScreen extends StatefulWidget {
  const SettingScreen({super.key});

  @override
  State<SettingScreen> createState() => _SettingScreenState();
}

class _SettingScreenState extends State<SettingScreen> {
  String _username = "로딩 중...";

  List<dynamic> emergencyContacts = [];

  @override
  void initState() {
    super.initState();
    _loadData();
  }

  Future<void> _loadData() async {
    try {
      final responses = await Future.wait([
        dio.get('/api/v1/auth/me'),
        dio.get('/api/v1/emergency-contacts'),
      ]);

      final userRes = responses[0];
      final contactRes = responses[1];

      final userData = userRes.data;
      final name = userData['username'];

      final contacts = contactRes.data;

      if (!mounted) return;

      setState(() {
        _username = name;
        emergencyContacts = contacts['data']['items'];
      });
    } catch (e) {
      debugPrint("데이터 로드 실패: $e");

      if (!mounted) return;

      setState(() {
        _username = "정보를 불러올 수 없음";
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return AppPageLayout(
      floatingActionButton: SafeArea(
        child: SizedBox(
          width: MediaQuery.of(context).size.width - 40,
          height: 52,
          child: ElevatedButton(
            onPressed: () {
              _showLogoutDialog(context);
            },
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.pptMain,
              foregroundColor: Colors.white,
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
              ),
              elevation: 0,
            ),
            child: const Text("로그아웃", style: TextStyle(fontSize: 16)),
          ),
        ),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('계정', style: TextStyle(fontSize: 16)),
          SettingInfoBox(child: Text(_username)),

          SizedBox(height: 20),
          Row(
            children: [
              const Text('비상연락망', style: TextStyle(fontSize: 16)),
              Spacer(),
              GestureDetector(
                onTap: () async {
                  final result = await context.push(
                    '/emergency-contact/create',
                  );

                  if (result == true) {
                    _loadData();
                  }
                },
                child: Text('추가'),
              ),
            ],
          ),
          const SizedBox(height: 12),

          if (emergencyContacts.isEmpty)
            const Text('현재 비상연락망이 없습니다.\n추가 버튼을 눌러 비상연락망을 추가해주세요.')
          else
            Column(
              children: emergencyContacts.map<Widget>((contact) {
                return Column(
                  children: [
                    SettingInfoBox(
                      onTap: () async {
                        final result = await context.push(
                          '/emergency-contact/detail',
                          extra: contact,
                        );

                        if (result == true) {
                          _loadData();
                        }
                      },
                      child: Container(
                        width: double.infinity,

                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(12),
                        ),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Row(
                                    children: [
                                      Text(
                                        contact['contact_name'] ?? '',
                                        style: const TextStyle(
                                          fontSize: 16,
                                          fontWeight: FontWeight.w700,
                                        ),
                                      ),

                                      const SizedBox(width: 8),

                                      Container(
                                        padding: const EdgeInsets.symmetric(
                                          horizontal: 8,
                                          vertical: 4,
                                        ),
                                        decoration: BoxDecoration(
                                          color: const Color(0xFFF3F4F6),
                                          borderRadius: BorderRadius.circular(
                                            999,
                                          ),
                                        ),
                                        child: Text(
                                          contact['relationship'] ?? '',
                                          style: const TextStyle(fontSize: 12),
                                        ),
                                      ),
                                    ],
                                  ),

                                  const SizedBox(height: 10),

                                  Text(
                                    contact['phone_number'] ?? '',
                                    style: const TextStyle(
                                      fontSize: 14,
                                      color: Colors.grey,
                                    ),
                                  ),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                    SizedBox(height: 12),
                  ],
                );
              }).toList(),
            ),
        ],
      ),
    );
  }

  void _showLogoutDialog(BuildContext context) {
    showDialog(
      context: context,
      barrierDismissible: true,
      builder: (BuildContext context) {
        return BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 5, sigmaY: 5),
          child: AlertDialog(
            backgroundColor: AppColors.pptBackground,
            contentPadding: const EdgeInsets.fromLTRB(24, 20, 24, 0),
            title: Text(
              '로그아웃  확인',
              style: Theme.of(context).textTheme.headlineSmall,
            ),
            content: const Text('현재 세션을 종료하고\n로그인 화면으로 이동하시겠습니까?'),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(), // 창 닫기
                child: const Text(
                  '취소',
                  style: TextStyle(color: AppColors.pptMain),
                ),
              ),
              TextButton(
                onPressed: () async {
                  await logout();
                  if (!context.mounted) return;
                  Navigator.of(context).pop();
                  context.go('/');
                },
                child: const Text(
                  '확인',
                  style: TextStyle(color: AppColors.logoRed),
                ),
              ),
            ],
          ),
        );
      },
    );
  }
}
