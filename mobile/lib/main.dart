import 'dart:async';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'core/session.dart';
import 'core/theme.dart';
import 'features/account.dart';
import 'features/auth.dart';
import 'features/discover.dart';
import 'features/journey.dart';
import 'widgets/ui.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final session = Session();
  runApp(PraveshApp(session: session));
  unawaited(session.restore()); // survive app restarts using the securely stored refresh token
}

GoRouter buildRouter(Session session) => GoRouter(
      initialLocation: '/home',
      refreshListenable: session,
      redirect: (ctx, state) {
        if (!session.ready) return '/splash';
        final authPage = state.matchedLocation == '/login' || state.matchedLocation == '/register';
        if (!session.signedIn) return authPage ? null : '/login';
        if (authPage || state.matchedLocation == '/splash') return '/home';
        return null;
      },
      routes: [
        GoRoute(path: '/splash', builder: (_, _) => const Scaffold(body: Center(child: LogoMark(size: 64)))),
        GoRoute(path: '/login', builder: (_, _) => const LoginScreen()),
        GoRoute(path: '/register', builder: (_, _) => const RegisterScreen()),
        StatefulShellRoute.indexedStack(
          builder: (c, s, shell) => HomeShell(shell: shell),
          branches: [
            StatefulShellBranch(routes: [GoRoute(path: '/home', builder: (_, _) => const DashboardScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/colleges', builder: (_, _) => const CollegesScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/mentor-ai', builder: (_, _) => const MentorChatScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/counselling', builder: (_, _) => const CounsellingScreen())]),
            StatefulShellBranch(routes: [GoRoute(path: '/more', builder: (_, _) => const MoreScreen())]),
          ],
        ),
        GoRoute(path: '/colleges/:slug', builder: (_, s) => CollegeDetailScreen(slug: s.pathParameters['slug']!)),
        GoRoute(path: '/compare', builder: (_, s) => CompareScreen(ids: s.uri.queryParameters['ids'] ?? '')),
        GoRoute(path: '/rank', builder: (_, _) => const RankScreen()),
        GoRoute(path: '/analysis', builder: (_, s) => AnalysisScreen(rank: s.uri.queryParameters['rank'])),
        GoRoute(path: '/cutoffs', builder: (_, _) => const CutoffsScreen()),
        GoRoute(path: '/seats', builder: (_, _) => const SeatMatrixScreen()),
        GoRoute(path: '/documents', builder: (_, _) => const DocumentsScreen()),
        GoRoute(path: '/choice-lists', builder: (_, _) => const ChoiceListsScreen()),
        GoRoute(path: '/profile', builder: (_, _) => const ProfileScreen()),
        GoRoute(path: '/notifications', builder: (_, _) => const NotificationsScreen()),
        GoRoute(path: '/mentors', builder: (_, _) => const MentorsScreen()),
        GoRoute(path: '/mentors/:id', builder: (_, s) => MentorDetailScreen(id: s.pathParameters['id']!)),
        GoRoute(path: '/plans', builder: (_, _) => const PlansScreen()),
        GoRoute(path: '/payments', builder: (_, _) => const PaymentsScreen()),
        GoRoute(path: '/support', builder: (_, _) => const SupportScreen()),
        GoRoute(path: '/settings', builder: (_, _) => const SettingsScreen()),
      ],
    );

class PraveshApp extends StatefulWidget {
  const PraveshApp({super.key, required this.session});
  final Session session;
  @override
  State<PraveshApp> createState() => _PraveshAppState();
}

class _PraveshAppState extends State<PraveshApp> {
  late final GoRouter _router = buildRouter(widget.session);
  @override
  Widget build(BuildContext context) => SessionScope(
        session: widget.session,
        child: MaterialApp.router(
          title: 'PraveshIQ',
          debugShowCheckedModeBanner: false,
          theme: buildTheme(),
          routerConfig: _router,
          builder: (c, child) => OfflineBanner(child: child!),
        ),
      );
}

class HomeShell extends StatelessWidget {
  const HomeShell({super.key, required this.shell});
  final StatefulNavigationShell shell;
  @override
  Widget build(BuildContext context) => Scaffold(
        body: shell,
        bottomNavigationBar: NavigationBar(
          selectedIndex: shell.currentIndex,
          onDestinationSelected: (i) => shell.goBranch(i, initialLocation: i == shell.currentIndex),
          destinations: const [
            NavigationDestination(icon: Icon(Icons.dashboard_outlined), selectedIcon: Icon(Icons.dashboard), label: 'Home'),
            NavigationDestination(icon: Icon(Icons.school_outlined), selectedIcon: Icon(Icons.school), label: 'Colleges'),
            NavigationDestination(icon: Icon(Icons.smart_toy_outlined), selectedIcon: Icon(Icons.smart_toy), label: 'AI mentor'),
            NavigationDestination(icon: Icon(Icons.fact_check_outlined), selectedIcon: Icon(Icons.fact_check), label: 'Counselling'),
            NavigationDestination(icon: Icon(Icons.menu), label: 'More'),
          ],
        ),
      );
}

/// Shows a banner when the device is offline; requests also retry with backoff.
class OfflineBanner extends StatefulWidget {
  const OfflineBanner({super.key, required this.child});
  final Widget child;
  @override
  State<OfflineBanner> createState() => _OfflineBannerState();
}

class _OfflineBannerState extends State<OfflineBanner> {
  bool _offline = false;
  StreamSubscription<List<ConnectivityResult>>? _sub;
  @override
  void initState() {
    super.initState();
    try {
      _sub = Connectivity().onConnectivityChanged.listen((r) => setState(() => _offline = r.every((x) => x == ConnectivityResult.none)));
    } catch (_) {
      // plugin unavailable (tests) — assume online
    }
  }

  @override
  void dispose() {
    _sub?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Column(children: [
        if (_offline)
          Material(color: Brand.amber, child: SafeArea(bottom: false, child: SizedBox(width: double.infinity, child: Padding(padding: const EdgeInsets.all(6), child: Text("You're offline — showing what we can. We'll retry when you're back.", textAlign: TextAlign.center, style: const TextStyle(color: Colors.white, fontSize: 12)))))),
        Expanded(child: widget.child),
      ]);
}
