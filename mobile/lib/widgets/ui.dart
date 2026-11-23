import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/theme.dart';

/// Loads data with loading, error (incl. offline + upgrade) and pull-to-refresh states.
class AsyncView<T> extends StatefulWidget {
  const AsyncView({super.key, required this.load, required this.builder});
  final Future<T> Function() load;
  final Widget Function(BuildContext context, T data, Future<void> Function() reload) builder;
  @override
  State<AsyncView<T>> createState() => _AsyncViewState<T>();
}

class _AsyncViewState<T> extends State<AsyncView<T>> {
  late Future<T> _f = widget.load();
  Future<void> reload() async {
    final f = widget.load();
    setState(() => _f = f);
    try {
      await f;
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) => FutureBuilder<T>(
        future: _f,
        builder: (c, s) {
          if (s.connectionState != ConnectionState.done) return const Center(child: CircularProgressIndicator());
          if (s.hasError) return ErrorView(error: s.error!, onRetry: reload);
          return RefreshIndicator(onRefresh: reload, child: widget.builder(c, s.data as T, reload));
        },
      );
}

class ErrorView extends StatelessWidget {
  const ErrorView({super.key, required this.error, this.onRetry});
  final Object error;
  final VoidCallback? onRetry;
  @override
  Widget build(BuildContext context) {
    final e = error is ApiException ? error as ApiException : null;
    return ListView(padding: const EdgeInsets.all(24), children: [
      const SizedBox(height: 48),
      Icon(e?.isOffline == true ? Icons.wifi_off_rounded : e?.needsUpgrade == true ? Icons.workspace_premium_outlined : Icons.error_outline, size: 48,
          color: e?.needsUpgrade == true ? Brand.saffron : Brand.rose),
      const SizedBox(height: 12),
      Text(e?.message ?? 'Something went wrong.', textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
      const SizedBox(height: 16),
      if (onRetry != null && e?.needsUpgrade != true) Center(child: OutlinedButton.icon(onPressed: onRetry, icon: const Icon(Icons.refresh), label: const Text('Try again'))),
    ]);
  }
}

class EmptyView extends StatelessWidget {
  const EmptyView({super.key, required this.title, this.body, this.icon = Icons.inbox_outlined, this.action});
  final String title;
  final String? body;
  final IconData icon;
  final Widget? action;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 40, horizontal: 24),
        child: Column(children: [
          CircleAvatar(radius: 26, backgroundColor: Brand.royal50, child: Icon(icon, color: Brand.royal)),
          const SizedBox(height: 12),
          Text(title, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700), textAlign: TextAlign.center),
          if (body != null) Padding(padding: const EdgeInsets.only(top: 6), child: Text(body!, textAlign: TextAlign.center, style: const TextStyle(color: Brand.ink500))),
          if (action != null) Padding(padding: const EdgeInsets.only(top: 14), child: action),
        ]),
      );
}

class StatusChip extends StatelessWidget {
  const StatusChip(this.status, {super.key});
  final String? status;
  @override
  Widget build(BuildContext context) {
    final s = status ?? '';
    final c = RegExp(r'verified|published|paid|active|completed|approved|confirmed|pass|strong').hasMatch(s)
        ? Brand.emerald
        : RegExp(r'reject|fail|refund|cancel|conflict|not_eligible').hasMatch(s)
            ? Brand.rose
            : RegExp(r'pending|review|processing|draft|correction|warn|aspir|concern').hasMatch(s)
                ? Brand.amber
                : Brand.royal;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
      decoration: BoxDecoration(color: c.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
      child: Text(humanize(s), style: TextStyle(color: c, fontSize: 12, fontWeight: FontWeight.w700)),
    );
  }
}

class SectionCard extends StatelessWidget {
  const SectionCard({super.key, this.title, required this.child, this.trailing, this.padding = const EdgeInsets.all(16)});
  final String? title;
  final Widget child;
  final Widget? trailing;
  final EdgeInsets padding;
  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: padding,
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            if (title != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: Row(children: [Expanded(child: Text(title!, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))), ?trailing]),
              ),
            child,
          ]),
        ),
      );
}

class KV extends StatelessWidget {
  const KV(this.k, this.v, {super.key});
  final String k;
  final String v;
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 5),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Expanded(child: Text(k, style: const TextStyle(color: Brand.ink500))),
          const SizedBox(width: 12),
          Flexible(child: Text(v, textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600))),
        ]),
      );
}

void toast(BuildContext context, String msg, {bool error = false}) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(msg), backgroundColor: error ? Brand.rose : Brand.ink900, behavior: SnackBarBehavior.floating));
}

Future<bool> confirmDialog(BuildContext context, String title, {String? body, String ok = 'Confirm', bool danger = false}) async =>
    await showDialog<bool>(
      context: context,
      builder: (c) => AlertDialog(title: Text(title), content: body == null ? null : Text(body), actions: [
        TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Cancel')),
        FilledButton(style: danger ? FilledButton.styleFrom(backgroundColor: Brand.rose) : null, onPressed: () => Navigator.pop(c, true), child: Text(ok)),
      ]),
    ) ??
    false;

/// Runs an async action, shows success/error feedback, returns the result or null.
Future<T?> runAction<T>(BuildContext context, Future<T> Function() fn, {String? success}) async {
  try {
    final r = await fn();
    if (success != null && context.mounted) toast(context, success);
    return r;
  } on ApiException catch (e) {
    if (context.mounted) toast(context, e.message, error: true);
    return null;
  }
}

class LogoMark extends StatelessWidget {
  const LogoMark({super.key, this.size = 40});
  final double size;
  @override
  Widget build(BuildContext context) => Container(
        width: size,
        height: size,
        decoration: BoxDecoration(gradient: const LinearGradient(colors: [Color(0xFF4A57E8), Color(0xFF1F2566)]), borderRadius: BorderRadius.circular(size * .25)),
        child: Icon(Icons.north_rounded, color: Brand.saffron, size: size * .6),
      );
}
