class HrvData {
  final DateTime measuredAt;
  final Map<String, double?> features;

  HrvData({required this.measuredAt, required this.features});

  factory HrvData.fromJson(Map<String, dynamic> json) {
    final rawFeatures = json['data']['features'] as Map<String, dynamic>;
    return HrvData(
      measuredAt: DateTime.parse(json['data']['measured_at']),
      features: rawFeatures.map(
        (k, v) => MapEntry(k, v == null ? null : (v as num).toDouble()),
      ),
    );
  }
}
