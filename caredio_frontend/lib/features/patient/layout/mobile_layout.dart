import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

class MobileLayout extends StatelessWidget {
  final Widget child;
  final Widget? bottomNavigationBar;

  const MobileLayout({
    super.key,
    required this.child,
    this.bottomNavigationBar,
  });

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      //상태바 스타일을 직접 정의합니다.
      value: const SystemUiOverlayStyle(
        statusBarColor: AppColors.pptBackground, // 상태바 배경색
        statusBarIconBrightness: Brightness.dark, // 안드로이드 아이콘: 검정색
      ),
      child: Scaffold(
        // 배경색을 상태바 색상과 맞춰주면 더 자연스럽습니다.
        backgroundColor: AppColors.pptBackground,
        body: Padding(
          // AppBar가 없으므로 상태바 영역을 침범하지 않게 top 패딩 유지
          padding: const EdgeInsets.only(top: 40),
          child: child,
        ),
        bottomNavigationBar: bottomNavigationBar,
      ),
    );
  }
}
