import 'package:caredio_frontend/features/patient/models/csv_upload_model.dart';
import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

class EcgGraph extends StatelessWidget {
  final List<EcgData> data;

  const EcgGraph({super.key, required this.data});

  @override
  Widget build(BuildContext context) {
    if (data.isEmpty) return const SizedBox.shrink();

    final spots = data.map((d) => FlSpot(d.index.toDouble(), d.value)).toList();

    final ys = data.map((d) => d.value).toList();
    final minY = ys.reduce((a, b) => a < b ? a : b);
    final maxY = ys.reduce((a, b) => a > b ? a : b);
    final padding = (maxY - minY) == 0 ? 0.1 : (maxY - minY) * 0.1;

    final double xInterval = (spots.length / 6).ceilToDouble();

    final double yInterval = (maxY - minY) / 4;

    return SizedBox(
      height: 200,
      child: LineChart(
        LineChartData(
          minX: spots.first.x,
          maxX: spots.last.x,
          minY: minY - padding,
          maxY: maxY + padding,
          lineBarsData: [
            LineChartBarData(
              spots: spots,
              isCurved: false,
              color: Colors.blue,
              dotData: const FlDotData(show: false),
              barWidth: 1,
            ),
          ],
          titlesData: FlTitlesData(
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,

                interval: xInterval,
                getTitlesWidget: (v, m) {
                  if (v == m.min || v == m.max) return const SizedBox.shrink();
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
                interval: yInterval,
                reservedSize: 52,
                getTitlesWidget: (v, _) => Text(
                  v.toStringAsFixed(2),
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
    );
  }
}
