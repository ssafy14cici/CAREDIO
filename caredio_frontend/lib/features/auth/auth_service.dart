import 'dart:convert';
import 'dart:math';
import 'package:caredio_frontend/core/contants/auth_constants.dart';
import 'package:caredio_frontend/features/auth/auth_token.dart';
import 'package:caredio_frontend/features/auth/models/auth_user.dart';
import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;
import 'package:flutter/material.dart';
import 'package:jwt_decoder/jwt_decoder.dart';
import 'package:shared_preferences/shared_preferences.dart';

class AuthService {
  static AuthUser? currentUser;
}

Future<void> saveCodeVerifier(String verifier) async {
  final prefs = await SharedPreferences.getInstance();
  await prefs.setString('code_verifier', verifier);
}

Future<String?> getStoredCodeVerifier() async {
  final prefs = await SharedPreferences.getInstance();
  final verifier = prefs.getString('code_verifier');
  await prefs.remove('code_verifier'); // ← 사용 후 즉시 삭제
  return verifier;
}

// ── PKCE 유틸 ─────────────────────────────────────────────────────────────
String generateCodeVerifier() {
  final random = Random.secure();
  final bytes = List<int>.generate(32, (_) => random.nextInt(256));
  return base64UrlEncode(bytes).replaceAll('=', '');
}

String generateCodeChallenge(String verifier) {
  final bytes = utf8.encode(verifier);
  final digest = sha256.convert(bytes);
  return base64UrlEncode(digest.bytes).replaceAll('=', '');
}

// ── Token 교환 ────────────────────────────────────────────────────────────
Future<Map<String, dynamic>?> handleAuthorizationCode(
  String code,
  String codeVerifier,
) async {
  final response = await http.post(
    Uri.parse('${AuthConstants.keycloakBase}/token'),
    headers: {'Content-Type': 'application/x-www-form-urlencoded'},
    body: {
      'grant_type': 'authorization_code',
      'client_id': AuthConstants.clientId,
      'code': code,
      'redirect_uri': AuthConstants.redirectUri,
      'code_verifier': codeVerifier,
    },
  );

  if (response.statusCode == 200) {
    final tokens = jsonDecode(response.body) as Map<String, dynamic>;
    if (tokens == null) {
      throw Exception('토큰 발급 실패');
    }

    final accessToken = tokens['access_token'] as String;
    final refreshToken = tokens['refresh_token'] as String;

    AuthToken.instance.setTokens(access: accessToken, refresh: refreshToken);

    final decodedToken = JwtDecoder.decode(accessToken);

    AuthService.currentUser = AuthUser.fromToken(decodedToken);
    return tokens;
  }
  debugPrint('Token exchange failed: ${response.statusCode} ${response.body}');
  return null;
}

Future<bool> logout() async {
  final refreshToken = AuthToken.instance.refreshToken;
  if (refreshToken == null) return false;

  try {
    final response = await http.post(
      Uri.parse('${AuthConstants.keycloakBase}/logout'),
      headers: {'Content-Type': 'application/x-www-form-urlencoded'},
      body: {
        'client_id': AuthConstants.clientId,
        'refresh_token': refreshToken,
      },
    );

    // 204가 정상 응답
    if (response.statusCode == 204 || response.statusCode == 200) {
      AuthToken.instance.clear();
      return true;
    }

    debugPrint('Logout failed: ${response.statusCode} ${response.body}');
    return false;
  } catch (e) {
    debugPrint('Logout error: $e');
    return false;
  }
}
