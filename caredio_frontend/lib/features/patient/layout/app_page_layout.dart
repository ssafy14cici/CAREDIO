import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class AppPageLayout extends StatelessWidget {
  final Widget child;
  final bool scrollable;
  final bool useSafeArea;
  final double horizontalPadding;
  final Widget? floatingActionButton;

  const AppPageLayout({
    super.key,

    required this.child,

    this.scrollable = true,
    this.useSafeArea = false,
    this.horizontalPadding = 20,
    this.floatingActionButton,
  });

  @override
  Widget build(BuildContext context) {
    final content = Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [const SizedBox(height: 20), child, const SizedBox(height: 40)],
    );

    final body = Container(
      color: AppColors.pptBackground,
      child: scrollable
          ? SingleChildScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: EdgeInsets.symmetric(horizontal: horizontalPadding),
              child: content,
            )
          : Padding(
              padding: EdgeInsets.symmetric(horizontal: horizontalPadding),
              child: content,
            ),
    );

    return Scaffold(
      backgroundColor: AppColors.pptBackground,
      floatingActionButton: floatingActionButton,
      body: useSafeArea ? SafeArea(child: body) : body,
    );
  }
}
