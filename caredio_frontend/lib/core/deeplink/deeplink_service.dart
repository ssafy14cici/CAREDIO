import 'package:app_links/app_links.dart';
import 'package:flutter/material.dart';

class DeepLinkService {
  static final _appLinks = AppLinks();

  static Future<void> init({
    required Future<void> Function(String code) onCodeReceived,
  }) async {
    // cold start 처리
    try {
      final initialUri = await _appLinks.getInitialLink(); // ← 버전에 맞게
      if (initialUri != null) {
        final code = initialUri.queryParameters['code'];
        if (code != null) {
          await onCodeReceived(code);
          return;
        }
      }
    } catch (e) {
      debugPrint('InitialAppLink error: $e');
    }

    // warm start 처리
    _appLinks.uriLinkStream.listen((uri) async {
      final code = uri.queryParameters['code'];
      if (code == null) return;
      try {
        await onCodeReceived(code);
      } catch (e) {
        debugPrint('DeepLink error: $e');
      }
    });
  }
}
