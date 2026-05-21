import 'package:flutter_riverpod/flutter_riverpod.dart';
import '../models/seizure_log_model.dart';

class SeizureLogNotifier extends StateNotifier<SeizureLogModel> {
  SeizureLogNotifier() : super(SeizureLogModel());

  void setDateTime(DateTime value) {
    state = SeizureLogModel(
      dateTime: value,
      duration: state.duration,
      seizureType: state.seizureType,
      detail: state.detail,
      intensity: state.intensity,
      trigger: state.trigger,
      description: state.description,
    );
  }

  void setDuration(int value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: value,
      seizureType: state.seizureType,
      detail: state.detail,
      intensity: state.intensity,
      trigger: state.trigger,
      description: state.description,
    );
  }

  void setSeizureType(String value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: state.duration,
      seizureType: value,
      detail: state.detail,
      intensity: state.intensity,
      trigger: state.trigger,
      description: state.description,
    );
  }

  void setDetail(String value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: state.duration,
      seizureType: state.seizureType,
      detail: value,
      intensity: state.intensity,
      trigger: state.trigger,
      description: state.description,
    );
  }

  void setIntensity(String value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: state.duration,
      seizureType: state.seizureType,
      detail: state.detail,
      intensity: value,
      trigger: state.trigger,
      description: state.description,
    );
  }

  void setTrigger(Set<String> value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: state.duration,
      seizureType: state.seizureType,
      detail: state.detail,
      intensity: state.intensity,
      trigger: value,
      description: state.description,
    );
  }

  void setDescription(String value) {
    state = SeizureLogModel(
      dateTime: state.dateTime,
      duration: state.duration,
      seizureType: state.seizureType,
      detail: state.detail,
      intensity: state.intensity,
      trigger: state.trigger,
      description: value,
    );
  }

  void reset() {
    state = SeizureLogModel();
  }
}

final seizureLogProvider =
    StateNotifierProvider<SeizureLogNotifier, SeizureLogModel>(
      (ref) => SeizureLogNotifier(),
    );
