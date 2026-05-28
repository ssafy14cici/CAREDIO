import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_datetime_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_description_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_detail_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_intensity_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_trigger_screen.dart';
import 'package:caredio_frontend/features/patient/record/seizure_log/screens/seizure_type_screen.dart';
import 'package:go_router/go_router.dart';

final List<RouteBase> seizureLogRoutes = [
  GoRoute(
    path: '/seizure-log/datetime',
    builder: (context, state) => const SeizureDatetimeScreen(),
  ),

  GoRoute(
    path: '/seizure-log/type',
    builder: (context, state) => const SeizureTypeScreen(),
  ),

  GoRoute(
    path: '/seizure-log/detail',
    builder: (context, state) => const SeizureDetailScreen(),
  ),

  GoRoute(
    path: '/seizure-log/intensity',
    builder: (context, state) => const SeizureIntensityScreen(),
  ),

  GoRoute(
    path: '/seizure-log/trigger',
    builder: (context, state) => const SeizureTriggerScreen(),
  ),

  GoRoute(
    path: '/seizure-log/description',
    builder: (context, state) => const SeizureDescriptionScreen(),
  ),
];
