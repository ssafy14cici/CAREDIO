import 'package:caredio_frontend/features/patient/setting/emergency_contact/screens/emergency_contact_create_screen.dart';
import 'package:caredio_frontend/features/patient/setting/emergency_contact/screens/emergency_contact_detail_screen.dart';
import 'package:go_router/go_router.dart';

final List<RouteBase> emergencyContactRoutes = [
  GoRoute(
    path: '/emergency-contact/create',
    builder: (context, state) => const EmergencyContactCreateScreen(),
  ),
  GoRoute(
    path: '/emergency-contact/detail',
    builder: (context, state) {
      final contact = state.extra as Map<String, dynamic>;

      return EmergencyContactDetailScreen(contact: contact);
    },
  ),
];
