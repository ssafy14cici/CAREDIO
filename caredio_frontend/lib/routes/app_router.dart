import 'package:caredio_frontend/features/auth/screens/login_screen.dart';
import 'package:caredio_frontend/features/doctor/patient_detail/screens/patient_detail_screen.dart';
import 'package:caredio_frontend/features/doctor/patient_list/screens/patient_list_screen.dart';
import 'package:caredio_frontend/features/patient/patient_root_tab.dart';
import 'package:caredio_frontend/features/patient/record/medication_log/screens/medication_log_screen.dart';
import 'package:caredio_frontend/features/patient/record/screens/medication_diary_entry_detail_screen.dart';
import 'package:caredio_frontend/features/patient/record/screens/log_complete_screen.dart';
import 'package:caredio_frontend/features/patient/record/screens/seizure_diary_entry_detail_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/routes/seizure_log_route.dart';
import 'package:caredio_frontend/features/patient/setting/emergency_contact/routes/emergency_contact_route.dart';
import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';

final GlobalKey<NavigatorState> navigatorKey = GlobalKey<NavigatorState>();

final GoRouter appRouter = GoRouter(
  navigatorKey: navigatorKey,

  initialLocation: '/',
  routes: [
    GoRoute(path: '/', builder: (context, state) => const LoginScreen()),
    ...seizureLogRoutes,
    ...emergencyContactRoutes,
    GoRoute(
      path: '/patients',
      builder: (context, state) => const PatientListScreen(),
      routes: [
        GoRoute(
          name: 'detail',
          path: ':id',
          builder: (context, state) {
            final id = state.pathParameters['id']!;
            return PatientDetailScreen(patientId: id);
          },
        ),
      ],
    ),
    GoRoute(
      path: '/patient-root-tab',
      builder: (context, state) {
        final tab = int.tryParse(state.uri.queryParameters['tab'] ?? '0') ?? 0;

        return PatientRootTab(initialIndex: tab);
      },
    ),

    GoRoute(
      path: '/diary/seizure/:id',
      builder: (context, state) {
        final id = state.pathParameters['id']!;

        return SeizureDiaryEntryDetailScreen(seizureId: int.parse(id));
      },
    ),

    GoRoute(
      path: '/diary/medicine/:id',
      builder: (context, state) {
        final id = state.pathParameters['id']!;

        return MedicationDiaryEntryDetailScreen(medicineId: int.parse(id));
      },
    ),

    GoRoute(
      path: '/medication-log',
      builder: (context, state) {
        return MedicationLogScreen();
      },
    ),

    GoRoute(
      path: '/log-complete',
      builder: (context, state) => const LogCompleteScreen(),
    ),
  ],
  errorBuilder: (context, state) {
    return Scaffold(
      appBar: AppBar(title: const Text("Page Not Found")),
      body: Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text("찾으려는 경로: ${state.uri}"),
            Text("에러 내용: ${state.error}"),
            ElevatedButton(
              onPressed: () => context.go('/'),
              child: const Text("홈으로 돌아가기"),
            ),
          ],
        ),
      ),
    );
  },
);
