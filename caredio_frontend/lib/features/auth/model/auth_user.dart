class AuthUser {
  final String id;
  final String username;
  final String name;
  final String email;

  AuthUser({
    required this.id,
    required this.username,
    required this.name,
    required this.email,
  });

  factory AuthUser.fromToken(Map<String, dynamic> token) {
    return AuthUser(
      id: token['sub'] ?? '',
      username: token['preferred_username'] ?? '',
      name: token['name'] ?? '',
      email: token['email'] ?? '',
    );
  }
}
