import 'dart:io';
import 'package:caredio_frontend/shared/dio/interceptor.dart';
import 'package:local_notifier/local_notifier.dart';
import 'package:path_provider/path_provider.dart';
import 'package:window_manager/window_manager.dart';
import 'package:caredio_frontend/core/deeplink/deeplink_service.dart';
import 'package:caredio_frontend/features/auth/auth_service.dart';
import 'package:caredio_frontend/shared/dio/dio_client.dart';
import 'package:flutter/material.dart';
import 'routes/app_router.dart';
import '/shared/theme/app_theme.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:flutter_dotenv/flutter_dotenv.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();

  await dotenv.load(fileName: ".env");

  if (Platform.isWindows) {
    Future<void> startPdfServer() async {
      final server = await HttpServer.bind(InternetAddress.anyIPv4, 8080);

      print('PDF 서버 실행');

      await for (HttpRequest request in server) {
        final bytes = await request.fold<List<int>>(
          [],
          (prev, element) => prev..addAll(element),
        );

        /// 헤더에서 파일명 받기
        final rawName = request.headers.value('x-file-name') ?? 'received.pdf';

        final fileName = Uri.decodeComponent(rawName);

        final downloads = await getDownloadsDirectory();

        if (downloads == null) {
          throw Exception('다운로드 폴더를 찾을 수 없습니다.');
        }

        final saveDir = Directory('${downloads.path}/Caredio');

        if (!await saveDir.exists()) {
          await saveDir.create(recursive: true);
        }

        final file = File('${saveDir.path}/$fileName');

        await file.writeAsBytes(bytes);

        print('PDF 저장 완료: ${file.path}');

        /// 윈도우 알림 표시
        final notification = LocalNotification(
          title: '$fileName 저장 완료',
          body: '저장 위치 : ${file.path}',
        );

        await notification.show();

        request.response.statusCode = 200;
        await request.response.close();
      }
    }

    startPdfServer();
    await localNotifier.setup(
      appName: 'Caredio',
      shortcutPolicy: ShortcutPolicy.requireCreate,
    );

    await windowManager.ensureInitialized();
    // 1. 바인딩 초기화 필수
    WidgetsFlutterBinding.ensureInitialized();

    // 2. window_manager 초기화
    await windowManager.ensureInitialized();

    // 3. (선택) 초기 창 설정 - 이 부분이 누락되면 setSize 시 에러가 날 수 있습니다.
    WindowOptions windowOptions = const WindowOptions(
      size: Size(1280, 800),
      center: true,
      backgroundColor: Colors.transparent,
      skipTaskbar: false,
      titleBarStyle: TitleBarStyle.normal,
    );

    windowManager.setMinimumSize(const Size(950, 600));

    windowManager.waitUntilReadyToShow(windowOptions, () async {
      await windowManager.show();
      await windowManager.focus();
    });
  }

  if (Platform.isAndroid) {
    DeepLinkService.init(onCodeReceived: AuthController.handleLoginCode);
    // 상태바 설정을 위해 먼저 초기화를 보장해야 합니다.
    WidgetsFlutterBinding.ensureInitialized();

    SystemChrome.setSystemUIOverlayStyle(
      const SystemUiOverlayStyle(
        statusBarColor: Colors.transparent, // 안드로이드: 상태바 배경색을 투명하게
        statusBarIconBrightness: Brightness.dark, // 안드로이드: 아이콘을 검정색으로 (밝은 배경용)
      ),
    );

    await initializeDateFormatting('ko_KR', null);
  }

  runApp(const ProviderScope(child: MyApp()));
}

class MyApp extends StatefulWidget {
  const MyApp({super.key});

  @override
  State<MyApp> createState() => _MyAppState();
}

class _MyAppState extends State<MyApp> with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this); // ← 등록
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this); // ← 해제
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      dio.interceptors.whereType<CustomInterceptor>().first.refreshIfNeeded();
    }
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp.router(
      debugShowCheckedModeBanner: false,
      theme: AppTheme.lightTheme,
      routerConfig: appRouter,
    );
  }
}

class AuthController {
  static Future<void> handleLoginCode(String code) async {
    final verifier = await getStoredCodeVerifier();
    if (verifier == null) return;

    final result = await handleAuthorizationCode(code, verifier);
    if (result == null) return;

    WidgetsBinding.instance.addPostFrameCallback((_) {
      appRouter.go('/patient-root-tab');
    });
  }
}
