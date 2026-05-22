import 'dart:async';
import 'package:caredio_frontend/features/doctor/layout/desktop_layout.dart';
import 'package:caredio_frontend/features/doctor/models/patient_detail_model.dart';
import 'package:caredio_frontend/features/doctor/patient_detail/widgets/bookmark_panel.dart';
import 'package:caredio_frontend/features/doctor/patient_detail/widgets/graph.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

Timer? _pollingTimer;

Future<List<dynamic>> fetchPatientRecordings(String patientId) async {
  try {
    final response = await dio.get('/api/v1/results?patient_id=$patientId');
    if (response.data['status'] == 'success') {
      return response.data['data'] ?? [];
    }
    return [];
  } catch (e) {
    debugPrint('Error fetching recordings: $e');
    return [];
  }
}

Future<Map<String, dynamic>?> fetchPatientLiveSession(String patientId) async {
  try {
    final response = await dio.get(
      '/api/v1/session/active?patient_id=$patientId',
    );
    if (response.data['status'] == 'success') {
      return response.data['data'];
    }
    return null;
  } catch (e) {
    debugPrint('Error fetching session: $e');
    return null;
  }
}

Future<Map<String, dynamic>?> fetchPatientLiveSessionResult(
  int sessionId, {
  int? afterFeatureId,
}) async {
  try {
    String url = '/api/v1/results/$sessionId/updates';
    if (afterFeatureId != null) {
      url += '?after_feature_id=$afterFeatureId';
    }
    final response = await dio.get(url);
    if (response.data['status'] == 'success') {
      return response.data['data'];
    }
    return null;
  } catch (e) {
    debugPrint('Error fetching session result: $e');
    return null;
  }
}

class PatientDetailScreen extends StatefulWidget {
  final String patientId;
  const PatientDetailScreen({super.key, required this.patientId});

  @override
  State<PatientDetailScreen> createState() => _PatientDetailScreenState();
}

class _PatientDetailScreenState extends State<PatientDetailScreen>
    with SingleTickerProviderStateMixin {
  late TabController _tabController;

  final StreamController<LiveEvent> _liveController =
      StreamController<LiveEvent>.broadcast();

  int? _currentSessionId;
  int? _afterFeatureId;

  String? patientName;

  final List<String> _liveHeaders = [
    'MeanNN',
    'SDNN',
    'RMSSD',
    'pNN20',
    'pNN50',
    'LF',
    'HF',
    'LFHF',
    'SD1',
    'SD2',
    'SD1SD2',
    'ApEn',
    'SampEn',
    'DFA1',
    'DFA2',
    'CorrDim',
    'MSE',
  ];

  Future<String?> fetchPatientName(String patientId) async {
    debugPrint('patientId = ${widget.patientId}');
    try {
      final res = await dio.get('/api/v1/assignments/$patientId');

      if (res.data['status'] == 'success') {
        return res.data['data']['name'];
      }
      return null;
    } catch (e) {
      debugPrint('Error fetching patient name: $e');
      return null;
    }
  }

  Future<void> loadPatientInfo() async {
    final name = await fetchPatientName(widget.patientId);

    if (!mounted) return;

    setState(() {
      patientName = name;
    });
  }

  @override
  void initState() {
    super.initState();

    _tabController = TabController(length: 2, vsync: this);
    _tabController.addListener(() {
      if (_tabController.indexIsChanging) return;
      if (_tabController.index == 0) {
        _startPolling(); // Live 탭 진입 시 폴링 시작
      } else {
        _stopPolling(); // Past 탭 진입 시 폴링 중단
      }
    });
    loadPatientInfo();
    loadSessionData();
    _startPolling();
  }

  void _startPolling() {
    if (_pollingTimer?.isActive ?? false) return;
    _pollingTimer = Timer.periodic(
      const Duration(seconds: 5),
      (_) => loadSessionData(),
    );
  }

  void _stopPolling() {
    _pollingTimer?.cancel();
    _pollingTimer = null;
  }

  void loadSessionData() async {
    try {
      if (_currentSessionId == null) {
        final res = await fetchPatientLiveSession(widget.patientId);
        debugPrint('Session Info: $res');
        if (res == null) return;
        _currentSessionId = res['session_id'];
      }

      final data = await fetchPatientLiveSessionResult(
        _currentSessionId!,
        afterFeatureId: _afterFeatureId,
      );
      if (data == null) return;

      final nextCursor = data['next_cursor'];
      if (nextCursor != null) {
        _afterFeatureId = nextCursor['after_feature_id'];
        debugPrint('[Polling] 다음 커서: feature=$_afterFeatureId');
      }

      final features = data['features'] as List<dynamic>? ?? [];
      if (features.isNotEmpty) {
        final points = features.map<HrvData>((item) {
          return HrvData(
            measuredAt: DateTime.parse(item['measured_at']),
            features: {
              'MeanNN': item['MeanNN'],
              'SDNN': item['SDNN'],
              'RMSSD': item['RMSSD'],
              'pNN20': item['pNN20'],
              'pNN50': item['pNN50'],
              'LF': item['LF'],
              'HF': item['HF'],
              'LFHF': item['LFHF'],
              'SD1': item['SD1'],
              'SD2': item['SD2'],
              'SD1SD2': item['SD1SD2'],
              'ApEn': item['ApEn'],
              'SampEn': item['SampEn'],
              'DFA1': item['DFA1'],
              'DFA2': item['DFA2'],
              'CorrDim': item['CorrDim'],
              'MSE': item['MSE'],
            },
          );
        }).toList();

        final isSnapshot = _afterFeatureId == null || features.length > 10;
        _liveController.add(LiveEvent(points: points, isSnapshot: isSnapshot));
      }

      if (mounted) setState(() {});
    } catch (e) {
      debugPrint('Error in sequence: $e');
    }
  }

  @override
  void dispose() {
    _stopPolling();
    _tabController.dispose();
    _liveController.close();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return DesktopLayout(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 40),
            child: Row(
              children: [
                IconButton(
                  icon: const Icon(Icons.arrow_back, color: AppColors.pptMain),
                  onPressed: () => context.pop(),
                ),
                const Text(
                  'Back to patients',
                  style: TextStyle(
                    fontSize: 16,
                    fontWeight: FontWeight.bold,
                    color: AppColors.pptMain,
                  ),
                ),
                const SizedBox(width: 32),
                Text(
                  '${patientName ?? ''} 환자',
                  style: const TextStyle(
                    fontSize: 20,
                    fontWeight: FontWeight.bold,
                  ),
                ),
                const Spacer(),
                Container(
                  width: 200,
                  height: 40,
                  padding: const EdgeInsets.all(4),
                  decoration: BoxDecoration(
                    color: const Color(0xFFE8E8E8),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: TabBar(
                    controller: _tabController,
                    indicator: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(8),
                    ),
                    labelColor: AppColors.pptMain,
                    unselectedLabelColor: Colors.grey,
                    indicatorSize: TabBarIndicatorSize.tab,
                    dividerColor: Colors.transparent,
                    tabs: const [
                      Tab(text: 'Live'),
                      Tab(text: 'Past'),
                    ],
                  ),
                ),
              ],
            ),
          ),
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                _LiveView(
                  stream: _liveController.stream,
                  headers: _liveHeaders,
                  sessionId: _currentSessionId,
                ),
                _HistoryView(patientId: widget.patientId),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _LiveView extends StatefulWidget {
  final Stream<LiveEvent> stream;
  final List<String> headers;
  final int? sessionId;
  const _LiveView({
    required this.stream,
    required this.headers,
    this.sessionId,
  });

  @override
  State<_LiveView> createState() => _LiveViewState();
}

class _LiveViewState extends State<_LiveView> {
  final List<HrvData> _liveData = [];
  StreamSubscription<LiveEvent>? _sub;

  @override
  void initState() {
    super.initState();
    _sub = widget.stream.listen((event) {
      if (!mounted) return;
      setState(() {
        if (event.isSnapshot) {
          _liveData.addAll(event.points);
        } else {
          final point = event.points.first;
          final exists = _liveData.any((e) => e.measuredAt == point.measuredAt);
          if (!exists) _liveData.add(point);
        }
        _liveData.sort((a, b) => a.measuredAt.compareTo(b.measuredAt));
      });
      debugPrint('[UI] 현재 총 ${_liveData.length}개');
    });
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (_liveData.isEmpty) {
      return const EmptyState(message: '실시간 데이터를 기다리는 중...');
    }
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: widget.headers.length,
      itemBuilder: (context, i) {
        return Padding(
          padding: const EdgeInsets.only(bottom: 24),
          child: Graph(
            data: _liveData,
            featureKey: widget.headers[i],
            sessionId: widget.sessionId,
          ),
        );
      },
    );
  }
}

class _HistoryView extends StatefulWidget {
  final String patientId;
  const _HistoryView({required this.patientId});

  @override
  State<_HistoryView> createState() => _HistoryViewState();
}

class _HistoryViewState extends State<_HistoryView> {
  List<HrvData> _sessionData = [];
  List<dynamic> _recordings = [];
  int? _selectedSessionId;
  bool _isLoading = true;
  bool _isPanelOpen = false;

  final GlobalKey<BookmarkPanelState> _bookmarkKey = GlobalKey();

  final List<String> _headers = [
    'MeanNN',
    'SDNN',
    'RMSSD',
    'pNN20',
    'pNN50',
    'LF',
    'HF',
    'LFHF',
    'SD1',
    'SD2',
    'SD1SD2',
    'ApEn',
    'SampEn',
    'DFA1',
    'CorrDim',
    'MSE',
  ];

  @override
  void initState() {
    super.initState();
    _loadInitialData();
  }

  Future<void> _loadInitialData() async {
    setState(() => _isLoading = true);

    final data = await fetchPatientRecordings(widget.patientId);

    // 디버그 로그 — 날짜가 안 나올 때 여기서 원인 확인
    debugPrint('[Past] recordings 총 ${data.length}개');
    for (final r in data) {
      debugPrint(
        '[Past] session_id=${r['session_id']} status=${r['status']} end_at=${r['end_at']}',
      );
    }

    setState(() {
      _recordings = data;
      _isLoading = false;
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_isLoading) return const Center(child: CircularProgressIndicator());

    return Row(
      children: [
        // 메인 콘텐츠
        Expanded(
          child: Column(
            children: [
              FilterBar(
                recordings: _recordings,
                onSessionLoaded: (data, sessionId) {
                  setState(() {
                    _sessionData = data;
                    _selectedSessionId = sessionId;
                    _isPanelOpen = false; // 세션 바뀌면 패널 닫기
                  });
                },
              ),
              Expanded(
                child: _sessionData.isEmpty
                    ? const EmptyState(message: '분석 이력이 없습니다')
                    : ListView(
                        padding: const EdgeInsets.all(16),
                        children: [
                          for (final header in _headers) ...[
                            Graph(
                              data: _sessionData,
                              featureKey: header,
                              sessionId: _selectedSessionId,
                              onBookmarkSaved: () {
                                _bookmarkKey.currentState?.fetch();
                              },
                            ),
                            const SizedBox(height: 24),
                          ],
                        ],
                      ),
              ),
            ],
          ),
        ),

        // 토글 버튼 + 슬라이드 패널
        if (_selectedSessionId != null)
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // 패널 열기/닫기 핸들
              GestureDetector(
                onTap: () => setState(() => _isPanelOpen = !_isPanelOpen),
                child: Container(
                  margin: const EdgeInsets.only(top: 24),
                  padding: const EdgeInsets.symmetric(
                    vertical: 12,
                    horizontal: 4,
                  ),
                  decoration: const BoxDecoration(
                    color: AppColors.pptMain,
                    borderRadius: BorderRadius.only(
                      topLeft: Radius.circular(8),
                      bottomLeft: Radius.circular(8),
                    ),
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(Icons.bookmark, size: 16, color: Colors.white),
                      const SizedBox(height: 6),
                      RotatedBox(
                        quarterTurns: 1,
                        child: Text(
                          '북마크',
                          style: const TextStyle(
                            color: Colors.white,
                            fontSize: 11,
                            fontWeight: FontWeight.bold,
                          ),
                        ),
                      ),
                      const SizedBox(height: 6),
                      Icon(
                        _isPanelOpen ? Icons.chevron_right : Icons.chevron_left,
                        size: 16,
                        color: Colors.white,
                      ),
                    ],
                  ),
                ),
              ),

              // 슬라이드 패널
              AnimatedContainer(
                duration: const Duration(milliseconds: 250),
                curve: Curves.easeInOut,
                width: _isPanelOpen ? 320 : 0,
                child: _isPanelOpen
                    ? SingleChildScrollView(
                        child: BookmarkPanel(
                          key: _bookmarkKey,
                          sessionId: _selectedSessionId!,
                        ),
                      )
                    : const SizedBox.shrink(),
              ),
            ],
          ),
      ],
    );
  }
}

class FilterBar extends StatefulWidget {
  final List<dynamic> recordings;
  final void Function(List<HrvData>, int?) onSessionLoaded;

  const FilterBar({
    super.key,
    required this.recordings,
    required this.onSessionLoaded,
  });

  @override
  State<FilterBar> createState() => _FilterBarState();
}

class _FilterBarState extends State<FilterBar> {
  OverlayEntry? _overlayEntry;
  String? selectedText;
  bool isOpen = false;

  void _showDropdown(Offset position) {
    setState(() => isOpen = true);

    final completedRecordings = widget.recordings
        .where((r) => r['status'] == 'COMPLETED')
        .toList();

    debugPrint('[FilterBar] COMPLETED 항목 수: ${completedRecordings.length}');

    _overlayEntry = OverlayEntry(
      builder: (context) => Stack(
        children: [
          Positioned.fill(
            child: GestureDetector(
              onTap: _hideDropdown,
              child: Container(color: Colors.transparent),
            ),
          ),
          Positioned(
            left: 32,
            top: position.dy + 40,
            child: Material(
              elevation: 6,
              borderRadius: BorderRadius.circular(8),
              child: Container(
                width: 300,
                constraints: const BoxConstraints(maxHeight: 250),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: completedRecordings.isEmpty
                    ? const Padding(
                        padding: EdgeInsets.all(16),
                        child: Text('기록이 없습니다.'),
                      )
                    : ListView(
                        padding: EdgeInsets.zero,
                        shrinkWrap: true,
                        children: completedRecordings.map((rec) {
                          final DateTime end = DateTime.parse(
                            rec['end_at'],
                          ).toLocal();
                          final String dateStr =
                              '${end.year}-${end.month.toString().padLeft(2, '0')}-${end.day.toString().padLeft(2, '0')}';
                          final String endTimeStr =
                              '${end.hour.toString().padLeft(2, '0')}:${end.minute.toString().padLeft(2, '0')} 측정 종료';

                          return _DateItem(
                            date: dateStr,
                            timeRange: endTimeStr,
                            onTap: () async {
                              setState(
                                () => selectedText = '$dateStr $endTimeStr',
                              );
                              _hideDropdown();

                              try {
                                final res = await dio.get(
                                  '/api/v1/results/${rec['session_id']}',
                                );
                                if (res.data['status'] == 'success') {
                                  final features =
                                      res.data['data']['features']
                                          as List<dynamic>;
                                  final hrvList = features.map<HrvData>((item) {
                                    return HrvData(
                                      measuredAt: DateTime.parse(
                                        item['measured_at'],
                                      ),
                                      features: {
                                        'MeanNN': item['MeanNN'],
                                        'SDNN': item['SDNN'],
                                        'RMSSD': item['RMSSD'],
                                        'pNN20': item['pNN20'],
                                        'pNN50': item['pNN50'],
                                        'LF': item['LF'],
                                        'HF': item['HF'],
                                        'LFHF': item['LFHF'],
                                        'SD1': item['SD1'],
                                        'SD2': item['SD2'],
                                        'SD1SD2': item['SD1SD2'],
                                        'ApEn': item['ApEn'],
                                        'SampEn': item['SampEn'],
                                        'DFA1': item['DFA1'],
                                        'DFA2': item['DFA2'],
                                        'CorrDim': item['CorrDim'],
                                        'MSE': item['MSE'],
                                      },
                                    );
                                  }).toList();
                                  widget.onSessionLoaded(
                                    hrvList,
                                    rec['session_id'] as int?,
                                  );
                                }
                              } catch (e) {
                                debugPrint('[FilterBar] 세션 로드 오류: $e');
                              }
                            },
                          );
                        }).toList(),
                      ),
              ),
            ),
          ),
        ],
      ),
    );

    Overlay.of(context).insert(_overlayEntry!);
  }

  void _hideDropdown() {
    _overlayEntry?.remove();
    _overlayEntry = null;
    setState(() => isOpen = false);
  }

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.symmetric(horizontal: 16),
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(8),
        color: Colors.white,
      ),
      padding: const EdgeInsets.all(16),
      child: Row(
        children: [
          GestureDetector(
            onTapDown: (details) {
              if (_overlayEntry == null) {
                _showDropdown(details.globalPosition);
              } else {
                _hideDropdown();
              }
            },
            child: Container(
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
              decoration: const BoxDecoration(
                border: Border(bottom: BorderSide(color: Colors.black)),
              ),
              child: Row(
                children: [
                  Text(selectedText ?? '날짜 선택'),
                  const SizedBox(width: 8),
                  Icon(
                    isOpen ? Icons.arrow_drop_up : Icons.arrow_drop_down,
                    color: Colors.black,
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _DateItem extends StatelessWidget {
  final String date;
  final String timeRange;
  final VoidCallback onTap;

  const _DateItem({
    required this.date,
    required this.timeRange,
    required this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
        child: Row(
          children: [
            Text(date, style: const TextStyle(fontWeight: FontWeight.w500)),
            const SizedBox(width: 8),
            Text(timeRange, style: const TextStyle(color: Colors.grey)),
          ],
        ),
      ),
    );
  }
}

class EmptyState extends StatelessWidget {
  final String message;
  const EmptyState({super.key, required this.message});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.show_chart, size: 48, color: Colors.grey),
          const SizedBox(height: 8),
          Text(
            message,
            textAlign: TextAlign.center,
            style: const TextStyle(color: Colors.grey),
          ),
        ],
      ),
    );
  }
}

class LiveEvent {
  final List<HrvData> points;
  final bool isSnapshot;
  LiveEvent({required this.points, this.isSnapshot = false});
}
