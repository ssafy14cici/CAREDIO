import 'package:flutter/material.dart';

class DiaryEntry {
  final int id;

  final String diaryType;

  final String time;

  final String type;

  final IconData icon;

  DiaryEntry({
    required this.id,
    required this.diaryType,
    required this.time,
    required this.type,
    required this.icon,
  });
}
