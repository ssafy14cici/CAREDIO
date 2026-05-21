class AuthToken {
  AuthToken._();
  static final instance = AuthToken._();

  String? accessToken;
  String? refreshToken;

  void setTokens({required String access, required String refresh}) {
    accessToken = access;
    refreshToken = refresh;
  }

  void clear() {
    accessToken = null;
    refreshToken = null;
  }
}
