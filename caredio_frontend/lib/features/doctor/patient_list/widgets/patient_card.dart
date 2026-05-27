import 'package:flutter/material.dart';

class PatientCard extends StatelessWidget {
  final String name;
  final bool isCritical;
  final VoidCallback onTap;

  const PatientCard({
    super.key,
    required this.name,
    required this.onTap,
    this.isCritical = false,
  });

  @override
  Widget build(BuildContext context) {
    return Material(
      color: Colors.transparent,
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: isCritical ? const Color(0xFFFFF1F1) : Colors.white,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(
              color: isCritical
                  ? const Color(0xFFDC5D5D)
                  : Colors.grey.shade300,
              width: isCritical ? 2 : 1,
            ),
            boxShadow: [
              BoxShadow(
                color: Colors.black.withValues(alpha: 0.05),
                blurRadius: 4,
              ),
            ],
          ),
          child: Center(
            child: Text(name, style: Theme.of(context).textTheme.titleLarge),
          ),
        ),
      ),
    );
  }
}
