import 'package:flutter/material.dart';
import 'dart:io';
import 'login_mobile_screen.dart';
import 'login_desktop_screen.dart';

class LoginScreen extends StatelessWidget {
  const LoginScreen({super.key});

  @override
  Widget build(BuildContext context) {
    if (Platform.isWindows) {
      return const LoginDesktopScreen();
    } else {
      return const LoginMobileScreen();
    }
  }
}
