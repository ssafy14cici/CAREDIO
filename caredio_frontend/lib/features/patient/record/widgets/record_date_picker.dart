import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class RecordDatePicker extends StatefulWidget {
  final DateTime selectedDate;
  final ValueChanged<DateTime> onDateChanged;

  const RecordDatePicker({
    super.key,
    required this.selectedDate,
    required this.onDateChanged,
  });

  @override
  State<RecordDatePicker> createState() => _RecordDatePickerState();
}

class _RecordDatePickerState extends State<RecordDatePicker> {
  late DateTime _selectedDate;

  @override
  void initState() {
    super.initState();
    _selectedDate = widget.selectedDate;
  }

  @override
  Widget build(BuildContext context) {
    return Theme(
      data: Theme.of(context).copyWith(
        colorScheme: ColorScheme.light(
          primary: AppColors.pptMain, // 선택된 날짜 배경색
          onPrimary: Colors.white, // 선택된 날짜 글자색
          surface: AppColors.pptBackground, // 달력 전체 배경색
          onSurface: Colors.black, // 일반 날짜 글자색
        ),

        // 오늘 날짜 테두리/텍스트 색
        datePickerTheme: DatePickerThemeData(
          todayForegroundColor: WidgetStateProperty.all(AppColors.logoRed),

          todayBackgroundColor: WidgetStateProperty.all(Colors.transparent),

          dayBackgroundColor: WidgetStateProperty.resolveWith((states) {
            if (states.contains(WidgetState.selected)) {
              return AppColors.pptMain;
            }
            return null;
          }),
        ),
      ),

      child: CalendarDatePicker(
        initialDate: _selectedDate,
        firstDate: DateTime(2020),
        lastDate: DateTime.now(),
        onDateChanged: (date) {
          setState(() {
            _selectedDate = date;
          });

          widget.onDateChanged(date);
        },
      ),
    );
  }
}
