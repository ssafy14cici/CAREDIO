import 'dart:convert';

import 'package:caredio_frontend/features/auth/auth_token.dart';
import 'package:caredio_frontend/features/doctor/layout/desktop_layout.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:local_notifier/local_notifier.dart';
import 'package:web_socket_channel/web_socket_channel.dart';
import 'package:window_manager/window_manager.dart';
import '../widgets/patient_card.dart';
import 'package:go_router/go_router.dart';

Future<dynamic> fetchPatientLists() async {
  try {
    // 실제 API 구조에 맞게 patientId를 쿼리 파라미터로 전달
    final response = await dio.get('/api/v1/assignments');
    return response.data;
  } catch (e) {
    debugPrint('Error fetching data: $e');
    return null;
  }
}

Future<dynamic> fetchAlerts() async {
  try {
    final response = await dio.get('/api/v1/alerts');
    return response.data;
  } catch (e) {
    debugPrint('Error fetching alerts: $e');
    return null;
  }
}

Future<void> markAlertAsRead(int alertId) async {
  try {
    await dio.patch('/api/v1/alerts/$alertId/read');
  } catch (e) {
    debugPrint('읽음 처리 실패: $e');
  }
}

class PatientListScreen extends StatefulWidget {
  const PatientListScreen({super.key});

  @override
  State<PatientListScreen> createState() => _PatientListScreenState();
}

class _PatientListScreenState extends State<PatientListScreen> {
  String query = '';
  List<dynamic> serverPatients = [];
  bool isLoading = true;

  bool isAlertExpanded = true;

  Map<String, List<dynamic>> groupedAlerts = {};

  WebSocketChannel? _channel;

  String selectedPeriod = 'all';

  final Set<String> expandedPatients = {};

  List<dynamic> filterAlertsByPeriod(List<dynamic> alerts) {
    if (selectedPeriod == 'all') return alerts;

    final now = DateTime.now();

    int days = switch (selectedPeriod) {
      '1d' => 1,
      '3d' => 3,
      '7d' => 7,
      '30d' => 30,
      _ => 9999,
    };

    return alerts.where((alert) {
      final triggeredAt = DateTime.tryParse(alert['triggered_at'] ?? '');

      if (triggeredAt == null) return false;

      return now.difference(triggeredAt).inDays <= days;
    }).toList();
  }

  @override
  void initState() {
    super.initState();
    // 화면에 진입하자마자 딱 한 번 실행
    _loadData();
    _connectAlertSocket();
  }

  @override
  void dispose() {
    _channel?.sink.close();
    super.dispose();
  }

  void _loadData() async {
    setState(() => isLoading = true);

    final patientResult = await fetchPatientLists();
    final alertResult = await fetchAlerts();

    if (patientResult != null && patientResult['status'] == 'success') {
      serverPatients = patientResult['data']['items'];
    }

    if (alertResult != null && alertResult['status'] == 'success') {
      final fetchedAlerts = alertResult['data']['alerts'] ?? [];

      groupedAlerts.clear();

      for (final alert in fetchedAlerts) {
        final patientId = alert['patient_id'].toString();

        groupedAlerts.putIfAbsent(patientId, () => []);

        groupedAlerts[patientId]!.add(alert);
      }
    }
    setState(() => isLoading = false);
  }

  Future<void> _connectAlertSocket() async {
    try {
      final profile = await dio.get('/api/v1/auth/me');
      final doctorId = profile.data['doctor_id'];
      final token = AuthToken.instance.accessToken;

      if (doctorId == null || token == null) {
        debugPrint('WebSocket 연결 실패: doctor_id 또는 token 없음');
        return;
      }

      _channel = WebSocketChannel.connect(
        Uri.parse(
          'wss://api.ssafywte.site/api/v1/alerts/ws/doctors/$doctorId'
          '?token=${Uri.encodeQueryComponent(token)}',
        ),
      );
    } catch (e) {
      debugPrint('WebSocket 연결 준비 실패: $e');
      return;
    }

    _channel!.stream.listen(
      (event) {
        try {
          final decoded = jsonDecode(event);

          final eventType = decoded['event_type'];

          // 연결 직후 snapshot
          if (eventType == 'DOCTOR_SNAPSHOT') {
            debugPrint('doctor snapshot 수신');
          }

          // 새 알림
          if (eventType == 'ALERT_CREATED') {
            final data = decoded['data'];

            final newAlert = {
              'alert_id': data['alert_id'],
              'alert_type': 'PREICTAL',
              'alert_level': data['alert_level'],
              'title': data['title'],
              'message': data['message'],
              'status': 'CREATED',
              'patient_id': data['patient_id'],
              'triggered_at': data['occurred_at'],
              'read_at': null,
            };

            final patientId = data['patient_id'].toString();

            groupedAlerts.putIfAbsent(patientId, () => []);

            final exists = groupedAlerts[patientId]!.any(
              (a) => a['alert_id'] == data['alert_id'],
            );

            final notification = LocalNotification(
              title: data['title'],
              body: data['message'],
            );
            final GlobalKey<NavigatorState> navigatorKey =
                GlobalKey<NavigatorState>();
            notification.onClick = () async {
              await windowManager.show();
              await windowManager.restore(); // 최소화 복구
              await windowManager.focus();

              Future.delayed(const Duration(milliseconds: 300), () {
                navigatorKey.currentContext?.goNamed(
                  // app_router.dart의 전역 키
                  'detail',
                  pathParameters: {'id': patientId},
                );
              });
            };

            notification.show();

            if (exists) return;

            setState(() {
              groupedAlerts[patientId]!.insert(0, newAlert);

              // 최대 30개만 유지
              if (groupedAlerts[patientId]!.length > 30) {
                groupedAlerts[patientId]!.removeLast();
              }
            });
          }
        } catch (e) {
          debugPrint('웹소켓 파싱 오류: $e');
        }
      },

      onError: (e) {
        debugPrint('웹소켓 오류: $e');
      },

      onDone: () async {
        debugPrint('웹소켓 연결 종료 — 재연결 시도');
        await Future.delayed(const Duration(seconds: 2));
        if (mounted) _connectAlertSocket();
      },
    );
  }

  @override
  Widget build(BuildContext context) {
    const double cardWidth = 220;
    const double spacing = 16;
    final maxWidth = (cardWidth * 4) + (spacing * 3);

    final filteredPatients = serverPatients.where((p) {
      final name = p['name']?.toString().toLowerCase() ?? '';
      return name.contains(query.toLowerCase());
    }).toList();

    final unreadCount = groupedAlerts.values
        .expand((e) => e)
        .where((a) => a['read_at'] == null)
        .length;

    final uniquePatients = {
      for (var p in filteredPatients) p['patient_id'].toString(): p,
    }.values.toList();

    // 여기서 한 번만 sort
    uniquePatients.sort((a, b) {
      final aId = a['patient_id'].toString();
      final bId = b['patient_id'].toString();

      final aAlerts = groupedAlerts[aId] ?? [];
      final bAlerts = groupedAlerts[bId] ?? [];

      final aCritical = aAlerts.any((e) => e['alert_level'] == 'CRITICAL');

      final bCritical = bAlerts.any((e) => e['alert_level'] == 'CRITICAL');

      if (aCritical != bCritical) {
        return aCritical ? -1 : 1;
      }

      DateTime aLatest = DateTime(2000);
      DateTime bLatest = DateTime(2000);

      if (aAlerts.isNotEmpty) {
        aLatest = aAlerts
            .map(
              (e) =>
                  DateTime.tryParse(e['triggered_at'] ?? '') ?? DateTime(2000),
            )
            .reduce((a, b) => a.isAfter(b) ? a : b);
      }

      if (bAlerts.isNotEmpty) {
        bLatest = bAlerts
            .map(
              (e) =>
                  DateTime.tryParse(e['triggered_at'] ?? '') ?? DateTime(2000),
            )
            .reduce((a, b) => a.isAfter(b) ? a : b);
      }

      final latestCompare = bLatest.compareTo(aLatest);

      if (latestCompare != 0) {
        return latestCompare;
      }

      final aUnread = aAlerts.any((e) => e['read_at'] == null);

      final bUnread = bAlerts.any((e) => e['read_at'] == null);

      if (aUnread != bUnread) {
        return aUnread ? -1 : 1;
      }

      return (a['name'] ?? '').toString().compareTo(
        (b['name'] ?? '').toString(),
      );
    });

    return DesktopLayout(
      child: isLoading
          ? const Center(child: CircularProgressIndicator())
          : LayoutBuilder(
              builder: (context, constraints) {
                return SingleChildScrollView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  child: ConstrainedBox(
                    constraints: BoxConstraints(
                      minHeight: constraints.maxHeight,
                    ),
                    // [변경 포인트 1] Center 대신 Align을 사용하여 상단 중앙에 배치
                    child: Align(
                      alignment: Alignment.topCenter,
                      child: ConstrainedBox(
                        constraints: BoxConstraints(maxWidth: maxWidth),
                        child: Padding(
                          // 상단 여백을 주어 너무 붙지 않게 조절
                          padding: const EdgeInsets.symmetric(vertical: 40),
                          child: Column(
                            // [변경 포인트 2] 위에서부터 쌓이도록 설정
                            mainAxisAlignment: MainAxisAlignment.start,
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Row(
                                children: [
                                  Expanded(
                                    child: TextField(
                                      decoration: InputDecoration(
                                        hintText: '환자 검색',
                                        prefixIcon: Icon(Icons.search),
                                      ),
                                      onChanged: (v) {
                                        setState(() {
                                          query = v;
                                        });
                                      },
                                    ),
                                  ),

                                  const SizedBox(width: 12),

                                  DropdownButton<String>(
                                    dropdownColor: AppColors.pptBackground,
                                    value: selectedPeriod,
                                    items: const [
                                      DropdownMenuItem(
                                        value: 'all',
                                        child: Text('전체 알림'),
                                      ),
                                      DropdownMenuItem(
                                        value: '1d',
                                        child: Text('1일'),
                                      ),
                                      DropdownMenuItem(
                                        value: '3d',
                                        child: Text('3일'),
                                      ),
                                      DropdownMenuItem(
                                        value: '7d',
                                        child: Text('7일'),
                                      ),
                                      DropdownMenuItem(
                                        value: '30d',
                                        child: Text('30일'),
                                      ),
                                    ],
                                    onChanged: (v) {
                                      setState(() {
                                        selectedPeriod = v!;
                                      });
                                    },
                                  ),
                                ],
                              ),

                              const SizedBox(height: 24),

                              if (filteredPatients.isNotEmpty)
                                ...uniquePatients.map((patient) {
                                  final patientId = patient['patient_id']
                                      .toString();

                                  final patientAlerts = filterAlertsByPeriod(
                                    groupedAlerts[patientId] ?? [],
                                  );

                                  filteredPatients.sort((a, b) {
                                    final aId = a['patient_id'].toString();
                                    final bId = b['patient_id'].toString();

                                    final aAlerts = groupedAlerts[aId] ?? [];
                                    final bAlerts = groupedAlerts[bId] ?? [];

                                    // 1. 위험 환자 우선
                                    final aCritical = aAlerts.any(
                                      (e) => e['alert_level'] == 'CRITICAL',
                                    );

                                    final bCritical = bAlerts.any(
                                      (e) => e['alert_level'] == 'CRITICAL',
                                    );

                                    if (aCritical != bCritical) {
                                      return aCritical ? -1 : 1;
                                    }

                                    // 2. 최신 알림 우선
                                    DateTime aLatest = DateTime(2000);
                                    DateTime bLatest = DateTime(2000);

                                    if (aAlerts.isNotEmpty) {
                                      aLatest = aAlerts
                                          .map(
                                            (e) =>
                                                DateTime.tryParse(
                                                  e['triggered_at'] ?? '',
                                                ) ??
                                                DateTime(2000),
                                          )
                                          .reduce(
                                            (a, b) => a.isAfter(b) ? a : b,
                                          );
                                    }

                                    if (bAlerts.isNotEmpty) {
                                      bLatest = bAlerts
                                          .map(
                                            (e) =>
                                                DateTime.tryParse(
                                                  e['triggered_at'] ?? '',
                                                ) ??
                                                DateTime(2000),
                                          )
                                          .reduce(
                                            (a, b) => a.isAfter(b) ? a : b,
                                          );
                                    }

                                    final latestCompare = bLatest.compareTo(
                                      aLatest,
                                    );

                                    if (latestCompare != 0) {
                                      return latestCompare;
                                    }

                                    // 3. unread 우선
                                    final aUnread = aAlerts.any(
                                      (e) => e['read_at'] == null,
                                    );

                                    final bUnread = bAlerts.any(
                                      (e) => e['read_at'] == null,
                                    );

                                    if (aUnread != bUnread) {
                                      return aUnread ? -1 : 1;
                                    }

                                    // 4. 이름순
                                    return (a['name'] ?? '')
                                        .toString()
                                        .compareTo(
                                          (b['name'] ?? '').toString(),
                                        );
                                  });

                                  final unreadCountPerPatient = patientAlerts
                                      .where((a) => a['read_at'] == null)
                                      .length;

                                  final hasCritical = patientAlerts.any(
                                    (a) => a['alert_level'] == 'CRITICAL',
                                  );

                                  return Container(
                                    margin: const EdgeInsets.only(bottom: 18),

                                    decoration: BoxDecoration(
                                      borderRadius: BorderRadius.circular(18),

                                      border: Border.all(
                                        color: hasCritical
                                            ? AppColors.logoRed
                                            : Colors.grey.shade300,
                                      ),

                                      color: AppColors.pptBackground,

                                      boxShadow: [
                                        BoxShadow(
                                          blurRadius: 10,
                                          color: Colors.black.withValues(
                                            alpha: 0.04,
                                          ),
                                        ),
                                      ],
                                    ),

                                    child: Theme(
                                      data: Theme.of(context).copyWith(
                                        dividerColor: Colors.transparent,
                                      ),

                                      child: Column(
                                        children: [
                                          InkWell(
                                            borderRadius:
                                                const BorderRadius.vertical(
                                                  top: Radius.circular(18),
                                                  bottom: Radius.circular(18),
                                                ),

                                            child: Theme(
                                              data: Theme.of(context).copyWith(
                                                dividerColor:
                                                    Colors.transparent,
                                              ),

                                              child: ExpansionTile(
                                                onExpansionChanged: (expanded) {
                                                  setState(() {
                                                    if (expanded) {
                                                      expandedPatients.add(
                                                        patientId,
                                                      );
                                                    } else {
                                                      expandedPatients.remove(
                                                        patientId,
                                                      );
                                                    }
                                                  });
                                                },
                                                tilePadding:
                                                    const EdgeInsets.symmetric(
                                                      horizontal: 20,
                                                      vertical: 10,
                                                    ),

                                                childrenPadding:
                                                    const EdgeInsets.only(
                                                      left: 20,
                                                      right: 20,
                                                      bottom: 20,
                                                    ),

                                                leading: Stack(
                                                  children: [
                                                    CircleAvatar(
                                                      radius: 28,

                                                      backgroundColor:
                                                          hasCritical
                                                          ? AppColors.logoRed
                                                                .withValues(
                                                                  alpha: 0.12,
                                                                )
                                                          : AppColors.pptSkyBlue
                                                                .withValues(
                                                                  alpha: 0.12,
                                                                ),

                                                      child: Icon(
                                                        Icons.person,

                                                        color: hasCritical
                                                            ? AppColors.logoRed
                                                            : AppColors.pptMain,
                                                      ),
                                                    ),

                                                    if (unreadCountPerPatient >
                                                        0)
                                                      Positioned(
                                                        right: 0,
                                                        top: 0,

                                                        child: Container(
                                                          padding:
                                                              const EdgeInsets.symmetric(
                                                                horizontal: 7,
                                                                vertical: 3,
                                                              ),

                                                          decoration: BoxDecoration(
                                                            color: AppColors
                                                                .logoRed,
                                                            borderRadius:
                                                                BorderRadius.circular(
                                                                  999,
                                                                ),
                                                          ),

                                                          child: Text(
                                                            unreadCountPerPatient
                                                                .toString(),

                                                            style: const TextStyle(
                                                              color: AppColors
                                                                  .pptBackground,
                                                              fontSize: 11,
                                                              fontWeight:
                                                                  FontWeight
                                                                      .bold,
                                                            ),
                                                          ),
                                                        ),
                                                      ),
                                                  ],
                                                ),

                                                title: Text(
                                                  patient['name'],

                                                  style: const TextStyle(
                                                    fontWeight: FontWeight.bold,
                                                    fontSize: 17,
                                                  ),
                                                ),

                                                subtitle:
                                                    patientAlerts.isNotEmpty
                                                    ? Padding(
                                                        padding:
                                                            const EdgeInsets.only(
                                                              top: 6,
                                                            ),

                                                        child: Text(
                                                          patientAlerts
                                                                  .first['message'] ??
                                                              '',
                                                          maxLines: 1,
                                                          overflow: TextOverflow
                                                              .ellipsis,
                                                        ),
                                                      )
                                                    : const Padding(
                                                        padding:
                                                            EdgeInsets.only(
                                                              top: 6,
                                                            ),

                                                        child: Text(
                                                          '알림 없음',
                                                          style: TextStyle(
                                                            color: Colors.grey,
                                                          ),
                                                        ),
                                                      ),

                                                children: [
                                                  if (patientAlerts.isNotEmpty)
                                                    ...patientAlerts.map((
                                                      alert,
                                                    ) {
                                                      final isRead =
                                                          alert['read_at'] !=
                                                          null;

                                                      final isCritical =
                                                          alert['alert_level'] ==
                                                          'CRITICAL';

                                                      final time =
                                                          DateTime.tryParse(
                                                            alert['triggered_at'] ??
                                                                '',
                                                          );

                                                      final formatted =
                                                          time != null
                                                          ? '${time.hour.toString().padLeft(2, '0')}:'
                                                                '${time.minute.toString().padLeft(2, '0')}'
                                                          : '';

                                                      return InkWell(
                                                        borderRadius:
                                                            BorderRadius.circular(
                                                              14,
                                                            ),

                                                        onTap: () async {
                                                          final alertId =
                                                              alert['alert_id'];

                                                          await markAlertAsRead(
                                                            alertId,
                                                          );

                                                          setState(() {
                                                            alert['read_at'] =
                                                                DateTime.now()
                                                                    .toIso8601String();
                                                          });
                                                          if (!context.mounted)
                                                            return;
                                                          context.goNamed(
                                                            'detail',
                                                            pathParameters: {
                                                              'id': patientId,
                                                            },
                                                          );
                                                        },

                                                        child: AnimatedOpacity(
                                                          duration:
                                                              const Duration(
                                                                milliseconds:
                                                                    200,
                                                              ),

                                                          opacity: isRead
                                                              ? 0.45
                                                              : 1,

                                                          child: Container(
                                                            margin:
                                                                const EdgeInsets.only(
                                                                  bottom: 12,
                                                                ),

                                                            padding:
                                                                const EdgeInsets.all(
                                                                  14,
                                                                ),

                                                            decoration: BoxDecoration(
                                                              borderRadius:
                                                                  BorderRadius.circular(
                                                                    14,
                                                                  ),

                                                              color: isCritical
                                                                  ? AppColors
                                                                        .logoRed
                                                                        .withValues(
                                                                          alpha:
                                                                              0.06,
                                                                        )
                                                                  : Colors
                                                                        .orange
                                                                        .withValues(
                                                                          alpha:
                                                                              0.06,
                                                                        ),
                                                            ),

                                                            child: Row(
                                                              crossAxisAlignment:
                                                                  CrossAxisAlignment
                                                                      .start,

                                                              children: [
                                                                Icon(
                                                                  isCritical
                                                                      ? Icons
                                                                            .warning_rounded
                                                                      : Icons
                                                                            .notifications_active,

                                                                  color:
                                                                      isCritical
                                                                      ? AppColors
                                                                            .logoRed
                                                                      : Colors
                                                                            .orange,
                                                                ),

                                                                const SizedBox(
                                                                  width: 12,
                                                                ),

                                                                Expanded(
                                                                  child: Column(
                                                                    crossAxisAlignment:
                                                                        CrossAxisAlignment
                                                                            .start,

                                                                    children: [
                                                                      Text(
                                                                        alert['message'] ??
                                                                            '',
                                                                      ),

                                                                      const SizedBox(
                                                                        height:
                                                                            8,
                                                                      ),

                                                                      Row(
                                                                        children: [
                                                                          Text(
                                                                            formatted,

                                                                            style: const TextStyle(
                                                                              color: Colors.grey,
                                                                              fontSize: 12,
                                                                            ),
                                                                          ),

                                                                          const Spacer(),

                                                                          if (!isRead)
                                                                            Container(
                                                                              width: 10,
                                                                              height: 10,

                                                                              decoration: const BoxDecoration(
                                                                                color: AppColors.logoRed,
                                                                                shape: BoxShape.circle,
                                                                              ),
                                                                            ),
                                                                        ],
                                                                      ),
                                                                    ],
                                                                  ),
                                                                ),
                                                              ],
                                                            ),
                                                          ),
                                                        ),
                                                      );
                                                    })
                                                  else
                                                    const Padding(
                                                      padding:
                                                          EdgeInsets.symmetric(
                                                            vertical: 20,
                                                          ),

                                                      child: Text(
                                                        '알림이 없습니다.',
                                                        style: TextStyle(
                                                          color: Colors.grey,
                                                        ),
                                                      ),
                                                    ),
                                                ],
                                                trailing: Row(
                                                  mainAxisSize:
                                                      MainAxisSize.min,

                                                  children: [
                                                    InkWell(
                                                      borderRadius:
                                                          BorderRadius.circular(
                                                            8,
                                                          ),

                                                      onTap: () {
                                                        context.goNamed(
                                                          'detail',
                                                          pathParameters: {
                                                            'id': patientId,
                                                          },
                                                        );
                                                      },

                                                      child: Container(
                                                        padding:
                                                            const EdgeInsets.symmetric(
                                                              horizontal: 10,
                                                              vertical: 6,
                                                            ),

                                                        decoration: BoxDecoration(
                                                          color: AppColors
                                                              .pptMain
                                                              .withValues(
                                                                alpha: 0.08,
                                                              ),
                                                          borderRadius:
                                                              BorderRadius.circular(
                                                                10,
                                                              ),
                                                        ),

                                                        child: const Row(
                                                          children: [
                                                            Text(
                                                              '상세보기',

                                                              style: TextStyle(
                                                                fontSize: 12,
                                                                fontWeight:
                                                                    FontWeight
                                                                        .w600,
                                                                color: AppColors
                                                                    .pptMain,
                                                              ),
                                                            ),

                                                            SizedBox(width: 4),

                                                            Icon(
                                                              Icons.open_in_new,
                                                              size: 16,
                                                              color: AppColors
                                                                  .pptMain,
                                                            ),
                                                          ],
                                                        ),
                                                      ),
                                                    ),

                                                    const SizedBox(width: 8),

                                                    AnimatedRotation(
                                                      turns:
                                                          expandedPatients
                                                              .contains(
                                                                patientId,
                                                              )
                                                          ? 0.5
                                                          : 0,
                                                      duration: const Duration(
                                                        milliseconds: 200,
                                                      ),
                                                      child: const Icon(
                                                        Icons.expand_more,
                                                      ),
                                                    ),
                                                  ],
                                                ),
                                              ),
                                            ),
                                          ),
                                        ],
                                      ),
                                    ),
                                  );
                                })
                              else
                                const Padding(
                                  padding: EdgeInsets.symmetric(vertical: 100),
                                  child: _EmptyView(),
                                ),

                              const SizedBox(height: 50),
                            ],
                          ),
                        ),
                      ),
                    ),
                  ),
                );
              },
            ),
    );
  }
}

class _EmptyView extends StatelessWidget {
  const _EmptyView();

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: const [
          Icon(Icons.person_off, size: 48, color: Colors.grey),
          SizedBox(height: 8),
          Text('환자가 없습니다', style: TextStyle(color: Colors.grey)),
        ],
      ),
    );
  }
}
