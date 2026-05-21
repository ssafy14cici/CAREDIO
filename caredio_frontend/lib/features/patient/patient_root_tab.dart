import 'package:caredio_frontend/features/patient/help/screens/help_screen.dart';
import 'package:caredio_frontend/features/patient/layout/mobile_layout.dart';
import 'package:caredio_frontend/features/patient/csv_upload/screens/csv_upload_screen.dart';
import 'package:caredio_frontend/features/patient/record/screens/record_screen.dart';
import 'package:caredio_frontend/features/patient/setting/screens/setting_screen.dart';
import 'package:caredio_frontend/theme/app_colors.dart';
import 'package:flutter/material.dart';

class PatientRootTab extends StatefulWidget {
  final int initialIndex;
  const PatientRootTab({super.key, this.initialIndex = 0});

  @override
  State<PatientRootTab> createState() => _PatientRootTabState();
}

class _PatientRootTabState extends State<PatientRootTab>
    with SingleTickerProviderStateMixin {
  late TabController controller;
  late int currentIndex;

  @override
  void initState() {
    super.initState();

    currentIndex = widget.initialIndex;
    controller = TabController(
      length: 4,
      vsync: this,
      initialIndex: currentIndex,
    );

    controller.addListener(() {
      if (controller.index != currentIndex) {
        setState(() {
          currentIndex = controller.index;
        });
      }
    });
  }

  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MobileLayout(
      child: TabBarView(
        physics: NeverScrollableScrollPhysics(),
        controller: controller,
        children: const [
          HelpScreen(),
          RecordScreen(),
          CsvUploadScreen(),
          SettingScreen(),
        ],
      ),
      bottomNavigationBar: BottomNavigationBar(
        backgroundColor: AppColors.pptBackground,
        selectedItemColor: AppColors.pptMain,
        unselectedItemColor: AppColors.pptSoftBlue,
        selectedFontSize: 10,
        unselectedFontSize: 10,
        type: BottomNavigationBarType.fixed,
        onTap: (int index) {
          setState(() {
            currentIndex = index;
            controller.animateTo(index);
          });
        },
        currentIndex: currentIndex,
        items: const [
          BottomNavigationBarItem(
            icon: Icon(Icons.notifications_active),
            label: '도움',
          ),
          BottomNavigationBarItem(icon: Icon(Icons.menu_book), label: '일지'),
          BottomNavigationBarItem(icon: Icon(Icons.upload_file), label: '전송'),
          BottomNavigationBarItem(icon: Icon(Icons.settings), label: '설정'),
        ],
      ),
    );
  }
}
