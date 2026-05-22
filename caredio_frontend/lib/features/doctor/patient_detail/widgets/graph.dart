import 'dart:math';
import 'package:caredio_frontend/features/doctor/models/patient_detail_model.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

class Graph extends StatefulWidget {
  final List<HrvData> data;
  final String featureKey;
  final int? sessionId;
  final VoidCallback? onBookmarkSaved;

  const Graph({
    super.key,
    required this.data,
    required this.featureKey,
    this.sessionId,
    this.onBookmarkSaved,
  });

  @override
  State<Graph> createState() => _GraphState();
}

class _GraphState extends State<Graph> {
  double? _startX;
  double? _endX;

  void _onTap(LineTouchResponse? response) {
    final spots = response?.lineBarSpots;
    if (spots == null || spots.isEmpty) return;

    final x = spots.first.x;

    setState(() {
      if (_startX == null || _endX != null) {
        // 첫 탭 or 리셋 후 탭 → 시작점
        _startX = x;
        _endX = null;
      } else {
        // 두 번째 탭 → 끝점
        if (x > _startX!) {
          _endX = x;
        } else {
          // 시작보다 앞을 찍으면 시작점 재설정
          _startX = x;
          _endX = null;
        }
      }
    });
  }

  void _resetSelection() => setState(() {
    _startX = null;
    _endX = null;
  });

  DateTime _xToDateTime(double x) {
    final base = widget.data.first.measuredAt;
    return base.add(Duration(milliseconds: (x * 1000).toInt()));
  }

  String _formatTime(DateTime dt) {
    final local = dt.toLocal();
    return '${local.hour.toString().padLeft(2, '0')}:'
        '${local.minute.toString().padLeft(2, '0')}:'
        '${local.second.toString().padLeft(2, '0')}';
  }

  void _showBookmarkDialog() {
    if (_startX == null || _endX == null) return;
    if (widget.sessionId == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('세션 정보가 없어 북마크를 저장할 수 없습니다')),
      );
      return;
    }

    final noteController = TextEditingController();
    final startDt = _xToDateTime(_startX!);
    final endDt = _xToDateTime(_endX!);

    showDialog(
      context: context,
      builder: (ctx) => AlertDialog(
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        title: const Text(
          '구간 북마크',
          style: TextStyle(fontWeight: FontWeight.bold),
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: const Color(0xFFF0F6FF),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Row(
                children: [
                  const Icon(
                    Icons.access_time,
                    size: 16,
                    color: Color(0xFF005FAA),
                  ),
                  const SizedBox(width: 8),
                  Text(
                    '${_formatTime(startDt)} ~ ${_formatTime(endDt)}',
                    style: const TextStyle(
                      fontSize: 13,
                      color: Color(0xFF005FAA),
                      fontWeight: FontWeight.w500,
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            TextField(
              controller: noteController,
              autofocus: true,
              maxLines: 3,
              decoration: InputDecoration(
                labelText: '메모',
                hintText: '예: 심박수 급상승 구간',
                border: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(8),
                ),
                focusedBorder: OutlineInputBorder(
                  borderRadius: BorderRadius.circular(8),
                  borderSide: const BorderSide(color: Color(0xFF005FAA)),
                ),
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('취소', style: TextStyle(color: Colors.grey)),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: const Color(0xFF005FAA),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(8),
              ),
            ),
            onPressed: () async {
              Navigator.pop(ctx);
              await _saveBookmark(noteController.text, startDt, endDt);
            },
            child: const Text('저장', style: TextStyle(color: Colors.white)),
          ),
        ],
      ),
    );
  }

  Future<void> _saveBookmark(
    String note,
    DateTime startDt,
    DateTime endDt,
  ) async {
    try {
      final res = await dio.post(
        '/api/v1/bookmarks',
        data: {
          'session_id': widget.sessionId,
          'start_at': startDt.toUtc().toIso8601String(),
          'end_at': endDt.toUtc().toIso8601String(),
          'note': note,
          'hrv_metric': widget.featureKey,
        },
      );

      if (!mounted) return;

      if (res.data['status'] == 'success') {
        _resetSelection();
        widget.onBookmarkSaved?.call();
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('북마크가 저장되었습니다'),
            backgroundColor: Color(0xFF005FAA),
          ),
        );
      } else {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('저장에 실패했습니다'),
            backgroundColor: Colors.red,
          ),
        );
      }
    } catch (e) {
      debugPrint('[Bookmark] 저장 오류: $e');
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('오류가 발생했습니다'),
            backgroundColor: Colors.red,
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final base = widget.data.first.measuredAt;

    final spots = widget.data
        .where((p) => p.features[widget.featureKey] != null)
        .map((p) {
          final x = p.measuredAt.difference(base).inMilliseconds / 1000.0;
          final y = p.features[widget.featureKey]!;
          return FlSpot(x, y);
        })
        .toList();

    if (spots.isEmpty) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            getUnitLabel(widget.featureKey),
            style: const TextStyle(fontWeight: FontWeight.bold),
          ),
          const SizedBox(height: 8),
          const Text('데이터 없음', style: TextStyle(color: Colors.grey)),
        ],
      );
    }

    final ys = spots.map((s) => s.y).toList();
    final minY = ys.reduce(min);
    final maxY = ys.reduce(max);
    final padding = (maxY - minY) == 0 ? 1.0 : (maxY - minY) * 0.1;

    final hasStart = _startX != null;
    final hasRange = _startX != null && _endX != null;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // 헤더 + 리셋 버튼
        Row(
          children: [
            Text(
              getUnitLabel(widget.featureKey),
              style: const TextStyle(fontWeight: FontWeight.bold),
            ),
            const Spacer(),
            if (hasStart)
              TextButton.icon(
                onPressed: _resetSelection,
                icon: const Icon(Icons.close, size: 14),
                label: const Text('선택 초기화', style: TextStyle(fontSize: 12)),
                style: TextButton.styleFrom(foregroundColor: Colors.grey),
              ),
          ],
        ),

        // 선택 상태 힌트
        if (widget.sessionId != null) ...[
          const SizedBox(height: 4),
          Text(
            hasRange
                ? '구간이 선택되었습니다. 북마크를 저장해보세요.'
                : hasStart
                ? '종료 지점을 선택하세요'
                : '그래프를 탭하여 시작 지점을 선택하세요',
            style: TextStyle(
              fontSize: 11,
              color: hasRange ? const Color(0xFF005FAA) : Colors.grey,
            ),
          ),
        ],

        const SizedBox(height: 8),

        SizedBox(
          height: 200,
          child: LineChart(
            LineChartData(
              minX: 0,
              maxX: spots.last.x,
              minY: minY - padding,
              maxY: maxY + padding,

              // 구간 하이라이트
              rangeAnnotations: hasRange
                  ? RangeAnnotations(
                      verticalRangeAnnotations: [
                        VerticalRangeAnnotation(
                          x1: _startX!,
                          x2: _endX!,
                          color: const Color(
                            0xFF005FAA,
                          ).withValues(alpha: 0.15),
                        ),
                      ],
                    )
                  : null,

              // 시작/끝 마커선
              extraLinesData: hasStart
                  ? ExtraLinesData(
                      verticalLines: [
                        VerticalLine(
                          x: _startX!,
                          color: const Color(0xFF005FAA),
                          strokeWidth: 1.5,
                          dashArray: [4, 4],
                          label: VerticalLineLabel(
                            show: true,
                            alignment: Alignment.topRight,
                            labelResolver: (_) => '시작',
                            style: const TextStyle(
                              fontSize: 10,
                              color: Color(0xFF005FAA),
                            ),
                          ),
                        ),
                        if (hasRange)
                          VerticalLine(
                            x: _endX!,
                            color: const Color(0xFF005FAA),
                            strokeWidth: 1.5,
                            dashArray: [4, 4],
                            label: VerticalLineLabel(
                              show: true,
                              alignment: Alignment.topLeft,
                              labelResolver: (_) => '종료',
                              style: const TextStyle(
                                fontSize: 10,
                                color: Color(0xFF005FAA),
                              ),
                            ),
                          ),
                      ],
                    )
                  : null,

              lineBarsData: [
                LineChartBarData(
                  spots: spots,
                  isCurved: false,
                  color: Colors.blue,
                  dotData: const FlDotData(show: false),
                  belowBarData: BarAreaData(
                    show: true,
                    color: Colors.blue.withValues(alpha: 0.1),
                  ),
                ),
              ],

              lineTouchData: LineTouchData(
                handleBuiltInTouches: true,
                touchCallback: (event, response) {
                  if (event is FlTapUpEvent) {
                    _onTap(response);
                  }
                },
                touchTooltipData: LineTouchTooltipData(
                  getTooltipItems: (spots) => spots
                      .map(
                        (s) => LineTooltipItem(
                          s.y.toStringAsFixed(2),
                          const TextStyle(color: Colors.white, fontSize: 11),
                        ),
                      )
                      .toList(),
                ),
              ),

              titlesData: FlTitlesData(
                bottomTitles: AxisTitles(
                  axisNameWidget: const Text(
                    '경과 시간 (초)',
                    style: TextStyle(fontSize: 11),
                  ),
                  axisNameSize: 20,
                  sideTitles: SideTitles(
                    showTitles: true,
                    getTitlesWidget: (v, m) {
                      if (v == m.min || v == m.max) {
                        return const SizedBox.shrink();
                      }

                      return Text(
                        v.toInt().toString(),
                        style: const TextStyle(fontSize: 10),
                      );
                    },
                  ),
                ),
                leftTitles: AxisTitles(
                  sideTitles: SideTitles(
                    showTitles: true,
                    reservedSize: 52,
                    getTitlesWidget: (v, _) => Text(
                      v.toStringAsFixed(1),
                      style: const TextStyle(fontSize: 10),
                    ),
                  ),
                ),
                topTitles: const AxisTitles(
                  sideTitles: SideTitles(showTitles: false),
                ),
                rightTitles: const AxisTitles(
                  sideTitles: SideTitles(showTitles: false),
                ),
              ),
              gridData: const FlGridData(show: true),
              borderData: FlBorderData(show: true),
            ),
          ),
        ),

        // 북마크 저장 버튼
        if (hasRange && widget.sessionId != null) ...[
          const SizedBox(height: 8),
          Align(
            alignment: Alignment.centerRight,
            child: ElevatedButton.icon(
              onPressed: _showBookmarkDialog,
              icon: const Icon(Icons.bookmark_add, size: 16),
              label: const Text('북마크 저장'),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF005FAA),
                foregroundColor: Colors.white,
                padding: const EdgeInsets.symmetric(
                  horizontal: 16,
                  vertical: 8,
                ),
                shape: RoundedRectangleBorder(
                  borderRadius: BorderRadius.circular(8),
                ),
              ),
            ),
          ),
        ],
      ],
    );
  }
}

String getUnitLabel(String label) {
  switch (label) {
    case 'MeanNN':
    case 'SDNN':
    case 'RMSSD':
    case 'SD1':
    case 'SD2':
      return '$label (ms)';
    case 'pNN50':
    case 'pNN20':
      return '$label (%)';
    case 'LF':
    case 'HF':
      return '$label (ms²)';
    default:
      return label;
  }
}
