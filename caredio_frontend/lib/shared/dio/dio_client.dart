import 'package:dio/dio.dart';
import 'package:caredio_frontend/shared/dio/interceptor.dart';

final dio = createDio();

Dio createDio() {
  final dio = Dio(
    BaseOptions(
      baseUrl: 'https://api.ssafywte.site',
      connectTimeout: const Duration(seconds: 5),
      receiveTimeout: const Duration(seconds: 5),
    ),
  );

  dio.interceptors.add(CustomInterceptor(dio));

  dio.interceptors.add(LogInterceptor(requestHeader: true, responseBody: true));

  return dio;
}
