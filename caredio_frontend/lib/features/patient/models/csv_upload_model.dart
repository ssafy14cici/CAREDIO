class EcgData {
  final int index; // x축 (샘플 순서)
  final double value; // y축 (ECG 값)

  EcgData({required this.index, required this.value});
}
