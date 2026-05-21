import 'dart:io';

class AuthConstants {
  static const keycloakBase =
      'https://auth.ssafywte.site/realms/oceansbio/protocol/openid-connect';

  // 플랫폼별 clientId 분기
  static String get clientId {
    if (Platform.isWindows) {
      return 'oceansbio-windows';
    } else {
      // 안드로이드/iOS 등 모바일용 ID
      return 'oceansbio-android';
    }
  }

  // 플랫폼별 redirectUri 분기
  static String get redirectUri {
    if (Platform.isWindows) {
      return 'http://127.0.0.1:49152/callback';
    } else {
      return 'com.oceansbio.android://callback';
    }
  }
}
