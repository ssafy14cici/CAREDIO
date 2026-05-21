import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class RecordTimePicker extends StatelessWidget {
  final TimeOfDay selectedTime;
  final VoidCallback onPressed;
  final String title;

  const RecordTimePicker({
    super.key,
    required this.selectedTime,
    required this.onPressed,
    required this.title,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Text(
          title,
          style: TextStyle(fontSize: 18, fontWeight: FontWeight.bold),
        ),

        const Spacer(),

        OutlinedButton(
          onPressed: onPressed,
          child: Text(
            '${selectedTime.hour.toString().padLeft(2, '0')}:'
            '${selectedTime.minute.toString().padLeft(2, '0')}',
            style: TextStyle(color: AppColors.pptMain),
          ),
        ),
      ],
    );
  }
}
