import 'package:flutter/material.dart';
import 'dart:io';
import 'login_mobile.dart';
import 'login_desktop.dart';

class LoginScreen extends StatelessWidget {
  const LoginScreen({super.key});

  @override
  Widget build(BuildContext context) {
    if (Platform.isWindows) {
      return const LoginDesktop();
    } else {
      return const LoginMobile();
    }
  }
}
