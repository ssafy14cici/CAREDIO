class SeizureLogModel {
  DateTime? dateTime;
  int? duration;
  String? seizureType;
  String? detail;
  String? intensity;
  Set<String>? trigger;
  String? description;

  SeizureLogModel({
    this.dateTime,
    this.duration,
    this.seizureType,
    this.detail,
    this.intensity,
    this.trigger,
    this.description,
  });

  Map<String, dynamic> toJson() {
    return {
      'dateTime': dateTime?.toIso8601String(),
      'duration': duration,
      'seizureType': seizureType,
      'detail': detail,
      'intensity': intensity,
      'trigger': trigger,
      'description': description,
    };
  }
}
