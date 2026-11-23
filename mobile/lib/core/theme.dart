import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

/// PraveshIQ brand tokens — identical to the web design system.
class Brand {
  static const ink950 = Color(0xFF0A0F2C);
  static const ink900 = Color(0xFF111842);
  static const ink500 = Color(0xFF5B648F);
  static const ink100 = Color(0xFFEEF0F7);
  static const ink50 = Color(0xFFF7F8FC);
  static const royal = Color(0xFF3742CF);
  static const royal50 = Color(0xFFEEF1FF);
  static const saffron = Color(0xFFF2A12A);
  static const emerald = Color(0xFF12A07A);
  static const rose = Color(0xFFDC3D52);
  static const amber = Color(0xFFE5A000);
}

ThemeData buildTheme() {
  final scheme = ColorScheme.fromSeed(seedColor: Brand.royal, primary: Brand.royal, secondary: Brand.saffron, surface: Colors.white, error: Brand.rose);
  final base = ThemeData(useMaterial3: true, colorScheme: scheme, scaffoldBackgroundColor: Brand.ink50);
  return base.copyWith(
    textTheme: base.textTheme.apply(bodyColor: Brand.ink900, displayColor: Brand.ink950),
    appBarTheme: const AppBarTheme(backgroundColor: Colors.white, foregroundColor: Brand.ink950, elevation: 0, scrolledUnderElevation: 1, centerTitle: false),
    cardTheme: CardThemeData(color: Colors.white, elevation: 0, margin: EdgeInsets.zero,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(18), side: const BorderSide(color: Color(0xFFE2E5F0)))),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: Color(0xFFD9DCEA))),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: Color(0xFFD9DCEA))),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(14), borderSide: const BorderSide(color: Brand.royal, width: 1.6)),
    ),
    filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(minimumSize: const Size(48, 50), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)))),
    outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(minimumSize: const Size(48, 48), shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)))),
    navigationBarTheme: const NavigationBarThemeData(backgroundColor: Colors.white, indicatorColor: Brand.royal50),
  );
}

final _inr = NumberFormat.decimalPattern('en_IN');
String num0(num? v) => v == null ? '—' : _inr.format(v);
String rupees(num? v) => v == null ? '—' : '₹${_inr.format(v)}';
String paise(num? v) => v == null ? '—' : '₹${_inr.format(v / 100)}';
String humanize(String? s) => s == null ? '—' : s.replaceAll('_', ' ').replaceFirstMapped(RegExp(r'^\w'), (m) => m[0]!.toUpperCase());
String fmtDate(String? iso) => iso == null ? '—' : DateFormat('d MMM y').format(DateTime.parse(iso).toLocal());
String fmtDateTime(String? iso) => iso == null ? '—' : DateFormat('d MMM y, h:mm a').format(DateTime.parse(iso).toLocal());
