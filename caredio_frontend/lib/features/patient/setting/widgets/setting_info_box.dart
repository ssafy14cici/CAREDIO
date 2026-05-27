import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class SettingInfoBox extends StatelessWidget {
  final Widget child;
  final VoidCallback? onTap; // 클릭 이벤트 여부

  const SettingInfoBox({super.key, required this.child, this.onTap});

  @override
  Widget build(BuildContext context) {
    // 1. 클릭 가능 여부 확인
    final bool isClickable = onTap != null;

    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        // 클릭 가능할 때와 아닐 때 테두리 색상을 살짝 다르게 줄 수도 있습니다.
        border: Border.all(color: AppColors.pptSoftBlue),
        borderRadius: BorderRadius.circular(8),
        color: AppColors.pptBackground, // 배경색 추가
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap, // onTap이 null이면 클릭 효과가 자동으로 비활성화됨
          borderRadius: BorderRadius.circular(8),
          child: Padding(
            padding: const EdgeInsets.all(15),
            child: Row(
              children: [
                Expanded(child: child), // 원래 내용
                if (isClickable) // 버튼일 때만 화살표 아이콘 표시
                  const Icon(Icons.chevron_right, color: Colors.grey, size: 20),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
