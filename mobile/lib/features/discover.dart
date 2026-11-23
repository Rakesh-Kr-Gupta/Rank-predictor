import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../core/api.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/ui.dart';

class DashboardScreen extends StatelessWidget {
  const DashboardScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: Text('Hi ${(context.session.user?['full_name'] as String? ?? '').split(' ').first}'), actions: [
          IconButton(tooltip: 'Notifications', onPressed: () => context.push('/notifications'), icon: const Icon(Icons.notifications_outlined)),
        ]),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/me/dashboard'),
          builder: (c, d, reload) {
            final comp = d['profile_completion'] as Map;
            final exam = d['exam'] as Map;
            final actions = (d['recommended_actions'] as List).cast<Map>();
            final deadlines = (d['upcoming_deadlines'] as List).cast<Map>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              Row(children: [
                Expanded(child: _Stat('Profile', '${comp['percent']}%', Icons.person_outline)),
                const SizedBox(width: 10),
                Expanded(child: _Stat('Exam', exam['air'] != null ? 'AIR ${num0(exam['air'] as num)}' : exam['marks'] != null ? '${exam['marks']} marks' : 'Add', Icons.school_outlined)),
              ]),
              const SizedBox(height: 10),
              Row(children: [
                Expanded(child: _Stat('Saved colleges', '${d['saved_colleges']}', Icons.favorite_border)),
                const SizedBox(width: 10),
                Expanded(child: _Stat('Unread alerts', '${d['unread_notifications']}', Icons.notifications_none)),
              ]),
              const SizedBox(height: 16),
              SectionCard(
                title: 'Next steps',
                child: Column(children: [
                  for (final a in actions)
                    ListTile(contentPadding: EdgeInsets.zero, title: Text(a['label'] as String, style: const TextStyle(fontWeight: FontWeight.w600)), subtitle: Text(a['why'] as String),
                        trailing: const Icon(Icons.chevron_right), onTap: () => context.push(_mapLink(a['link'] as String))),
                  if (actions.isEmpty) const Text("You're all caught up."),
                ]),
              ),
              const SizedBox(height: 12),
              SectionCard(
                title: 'Verified deadlines',
                child: Column(children: [
                  for (final dl in deadlines) ListTile(contentPadding: EdgeInsets.zero, leading: const Icon(Icons.event_outlined), title: Text(dl['title'] as String), subtitle: Text('${dl['authority']} · ${fmtDateTime(dl['ends_at'] as String)}')),
                  if (deadlines.isEmpty) const Text('No verified deadlines in the next 30 days.', style: TextStyle(color: Brand.ink500)),
                ]),
              ),
              const SizedBox(height: 12),
              Wrap(spacing: 8, runSpacing: 8, children: [
                for (final t in [('Rank predictor', '/rank', Icons.calculate_outlined), ('Admission analysis', '/analysis', Icons.balance_outlined), ('Cutoffs', '/cutoffs', Icons.table_chart_outlined),
                  ('Seat matrix', '/seats', Icons.layers_outlined), ('Compare', '/compare', Icons.compare_arrows), ('Mentors', '/mentors', Icons.support_agent)])
                  ActionChip(avatar: Icon(t.$3, size: 18), label: Text(t.$1), onPressed: () => context.push(t.$2)),
              ]),
            ]);
          },
        ),
      );
}

String _mapLink(String web) => switch (web) {
      '/app/profile' => '/profile',
      '/app/rank-predictor' => '/rank',
      '/app/analysis' => '/analysis',
      '/app/documents' => '/documents',
      '/app/counselling' => '/counselling',
      _ => '/home',
    };

class _Stat extends StatelessWidget {
  const _Stat(this.label, this.value, this.icon);
  final String label, value;
  final IconData icon;
  @override
  Widget build(BuildContext context) => Card(
      child: Padding(
          padding: const EdgeInsets.all(14),
          child: Row(children: [
            CircleAvatar(backgroundColor: Brand.royal50, child: Icon(icon, color: Brand.royal)),
            const SizedBox(width: 10),
            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(label, style: const TextStyle(color: Brand.ink500, fontSize: 12)),
              Text(value, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 18), overflow: TextOverflow.ellipsis),
            ])),
          ])));
}

// ---------------------------------------------------------------- colleges ----
class CollegesScreen extends StatefulWidget {
  const CollegesScreen({super.key});
  @override
  State<CollegesScreen> createState() => _CollegesScreenState();
}

class _CollegesScreenState extends State<CollegesScreen> {
  final _items = <Map<String, dynamic>>[];
  final _scroll = ScrollController();
  String _q = '', _state = '', _type = '';
  int _page = 1, _pages = 1, _total = 0;
  bool _loading = false;
  ApiException? _error;
  List<Map> _states = [];

  @override
  void initState() {
    super.initState();
    _load(reset: true);
    context.api.get<Map<String, dynamic>>('/public/reference').then((r) => setState(() => _states = (r['states'] as List).cast<Map>())).catchError((_) {});
    _scroll.addListener(() {
      if (_scroll.position.pixels > _scroll.position.maxScrollExtent - 300 && !_loading && _page < _pages) _load();
    });
  }

  Future<void> _load({bool reset = false}) async {
    if (reset) {
      _page = 0;
      _items.clear();
    }
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final r = await context.api.get<Map<String, dynamic>>('/public/colleges', query: {'page': _page + 1, 'page_size': 20, 'q': _q, 'state': _state, 'type': _type, 'sort': 'name'});
      setState(() {
        _page = r['page'] as int;
        _pages = r['pages'] as int;
        _total = r['total'] as int;
        _items.addAll((r['items'] as List).cast<Map<String, dynamic>>());
      });
    } on ApiException catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Explore colleges')),
        body: Column(children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 4),
            child: TextField(
              decoration: const InputDecoration(hintText: 'Search college, city or code', prefixIcon: Icon(Icons.search)),
              textInputAction: TextInputAction.search,
              onSubmitted: (v) {
                _q = v;
                _load(reset: true);
              },
            ),
          ),
          SizedBox(
            height: 48,
            child: ListView(scrollDirection: Axis.horizontal, padding: const EdgeInsets.symmetric(horizontal: 12), children: [
              _Filter(label: _state.isEmpty ? 'All states' : _state, onTap: () async {
                final v = await _pick(context, 'State', {'': 'All states', for (final s in _states) s['code'] as String: s['name'] as String});
                if (v != null) {
                  _state = v;
                  _load(reset: true);
                }
              }),
              _Filter(label: _type.isEmpty ? 'All types' : humanize(_type), onTap: () async {
                final v = await _pick(context, 'Type', {'': 'All types', 'government': 'Government', 'private': 'Private', 'deemed': 'Deemed', 'aiims': 'AIIMS', 'central': 'Central'});
                if (v != null) {
                  _type = v;
                  _load(reset: true);
                }
              }),
              Center(child: Text('  $_total colleges', style: const TextStyle(color: Brand.ink500))),
            ]),
          ),
          Expanded(
            child: _error != null && _items.isEmpty
                ? ErrorView(error: _error!, onRetry: () => _load(reset: true))
                : RefreshIndicator(
                    onRefresh: () => _load(reset: true),
                    child: ListView.separated(
                      controller: _scroll,
                      padding: const EdgeInsets.all(12),
                      itemCount: _items.length + 1,
                      separatorBuilder: (_, _) => const SizedBox(height: 8),
                      itemBuilder: (c, i) {
                        if (i == _items.length) {
                          return _loading ? const Padding(padding: EdgeInsets.all(16), child: Center(child: CircularProgressIndicator())) : _items.isEmpty ? const EmptyView(title: 'No colleges match', body: 'Only verified, published colleges are listed.') : const SizedBox(height: 24);
                        }
                        final col = _items[i];
                        return Card(
                          child: ListTile(
                            title: Text(col['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                            subtitle: Text('${col['city'] ?? ''} ${col['state_code']} · ${humanize(col['institution_type'] as String)}'),
                            trailing: const Icon(Icons.chevron_right),
                            onTap: () => context.push('/colleges/${col['slug']}'),
                          ),
                        );
                      },
                    ),
                  ),
          ),
        ]),
      );
}

class _Filter extends StatelessWidget {
  const _Filter({required this.label, required this.onTap});
  final String label;
  final VoidCallback onTap;
  @override
  Widget build(BuildContext context) => Padding(padding: const EdgeInsets.only(right: 8), child: ActionChip(label: Text(label), avatar: const Icon(Icons.tune, size: 16), onPressed: onTap));
}

Future<String?> _pick(BuildContext context, String title, Map<String, String> options) => showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (c) => ListView(shrinkWrap: true, children: [
        Padding(padding: const EdgeInsets.all(12), child: Text(title, style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 16))),
        for (final e in options.entries) ListTile(title: Text(e.value), onTap: () => Navigator.pop(c, e.key)),
      ]),
    );

class CollegeDetailScreen extends StatelessWidget {
  const CollegeDetailScreen({super.key, required this.slug});
  final String slug;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('College')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/public/colleges/$slug'),
          builder: (c, d, reload) {
            final col = d['college'] as Map;
            final fees = (d['fees'] as List).cast<Map>();
            final trends = (d['cutoff_trends'] as List).cast<Map>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              Text(col['name'] as String, style: Theme.of(c).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
              const SizedBox(height: 4),
              Text('${col['city'] ?? ''}, ${col['state_name'] ?? col['state_code']}', style: const TextStyle(color: Brand.ink500)),
              const SizedBox(height: 8),
              Wrap(spacing: 6, children: [StatusChip(col['institution_type'] as String), StatusChip(col['verification_status'] as String)]),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(child: FilledButton.icon(onPressed: () => runAction(c, () => c.api.post<dynamic>('/me/saved-colleges', {'college_id': col['id']}), success: 'Saved'), icon: const Icon(Icons.favorite_border), label: const Text('Save'))),
                const SizedBox(width: 8),
                Expanded(child: OutlinedButton.icon(onPressed: () => c.push('/compare?ids=${col['id']}'), icon: const Icon(Icons.compare_arrows), label: const Text('Compare'))),
              ]),
              const SizedBox(height: 16),
              SectionCard(title: 'Closing ranks (last round per year)', child: Column(children: [
                for (final t in trends.take(6)) ...[
                  Align(alignment: Alignment.centerLeft, child: Text('${t['quota_code']} · ${t['category_code']} · ${t['authority_code']}', style: const TextStyle(fontWeight: FontWeight.w700))),
                  for (final p in (t['points'] as List).cast<Map>().reversed) KV('${p['year']} (${p['round']})', num0(p['closing_rank'] as num?)),
                  const Divider(),
                ],
                if (trends.isEmpty) const Text('No published cutoffs yet.', style: TextStyle(color: Brand.ink500)),
              ])),
              const SizedBox(height: 12),
              SectionCard(title: 'Fees (year-specific)', child: Column(children: [
                for (final f in fees) KV('${f['year']} · ${f['quota_code']}${f['is_historical'] == true ? ' (historical)' : ''}', '${rupees(f['tuition_per_year'] as num?)} tuition'),
                if (fees.isEmpty) const Text('No verified fee records yet.', style: TextStyle(color: Brand.ink500)),
              ])),
              const SizedBox(height: 12),
              SectionCard(title: 'Key facts', child: Column(children: [
                KV('Established', '${col['established_year'] ?? '—'}'),
                KV('Hospital beds', num0(col['hospital_beds'] as num?)),
                KV('Hostel', col['hostel_available'] == null ? '—' : (col['hostel_available'] == true ? 'Available' : 'Not available')),
                KV('Service bond', col['bond_years'] != null ? '${col['bond_years']} years' : 'None recorded'),
              ])),
              const SizedBox(height: 12),
              Text(d['disclaimer'] as String, style: const TextStyle(color: Brand.ink500, fontSize: 12)),
            ]);
          },
        ),
      );
}

class CompareScreen extends StatelessWidget {
  const CompareScreen({super.key, required this.ids});
  final String ids;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Compare colleges')),
        body: ids.isEmpty
            ? const EmptyView(title: 'Pick colleges to compare', body: 'Use "Compare" on a college page.')
            : AsyncView<Map<String, dynamic>>(
                load: () => context.api.get('/public/compare', query: {'ids': ids}),
                builder: (c, d, _) {
                  final cols = (d['colleges'] as List).cast<Map>();
                  return ListView(padding: const EdgeInsets.all(16), children: [
                    for (final x in cols)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: SectionCard(title: (x['college'] as Map)['name'] as String, child: Column(children: [
                          KV('Type', humanize((x['college'] as Map)['institution_type'] as String)),
                          KV('Tuition', (x['fees'] as List).isEmpty ? '—' : rupees(((x['fees'] as List).first as Map)['tuition_per_year'] as num?)),
                          KV('Hospital beds', num0((x['college'] as Map)['hospital_beds'] as num?)),
                        ])),
                      ),
                  ]);
                },
              ),
      );
}

// ---------------------------------------------------------------- tools ----
class RankScreen extends StatefulWidget {
  const RankScreen({super.key});
  @override
  State<RankScreen> createState() => _RankScreenState();
}

class _RankScreenState extends State<RankScreen> {
  final _marks = TextEditingController();
  Map<String, dynamic>? _r;
  bool _busy = false;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Rank predictor')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          TextField(controller: _marks, keyboardType: const TextInputType.numberWithOptions(decimal: true), decoration: const InputDecoration(labelText: 'Your NEET marks (out of 720)')),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _busy
                ? null
                : () async {
                    final m = double.tryParse(_marks.text);
                    if (m == null || m < -180 || m > 720) return toast(context, 'Enter marks between -180 and 720', error: true);
                    setState(() => _busy = true);
                    final r = await runAction(context, () => context.api.post<Map<String, dynamic>>('/public/rank/predict', {'marks': m}));
                    if (mounted) setState(() { _r = r; _busy = false; });
                  },
            child: const Text('Estimate my rank range'),
          ),
          const SizedBox(height: 16),
          if (_r != null && _r!['status'] == 'ok')
            Card(
              color: Brand.ink900,
              child: Padding(
                padding: const EdgeInsets.all(18),
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text('Estimated AIR range · ${_r!['target_year']}', style: const TextStyle(color: Colors.white70)),
                  const SizedBox(height: 6),
                  Text('${num0(_r!['range_low'] as num)} – ${num0(_r!['range_high'] as num)}', style: const TextStyle(color: Colors.white, fontSize: 28, fontWeight: FontWeight.w800)),
                  Text('Confidence: ${_r!['confidence']}', style: const TextStyle(color: Brand.saffron)),
                  const SizedBox(height: 10),
                  Text(_r!['explanation'] as String, style: const TextStyle(color: Colors.white70)),
                ]),
              ),
            ),
          if (_r != null && _r!['status'] != 'ok') SectionCard(child: Text(_r!['explanation'] as String? ?? 'Not enough published data for an estimate.')),
          if (_r != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(_r!['disclaimer'] as String, style: const TextStyle(fontSize: 12, color: Brand.ink500))),
          if (_r?['status'] == 'ok') TextButton(onPressed: () => context.push('/analysis?rank=${_r!['point_estimate']}'), child: const Text('See colleges for this rank →')),
        ]),
      );
}

class AnalysisScreen extends StatefulWidget {
  const AnalysisScreen({super.key, this.rank});
  final String? rank;
  @override
  State<AnalysisScreen> createState() => _AnalysisScreenState();
}

class _AnalysisScreenState extends State<AnalysisScreen> {
  late final _rank = TextEditingController(text: widget.rank ?? '');
  Map<String, dynamic>? _r;
  bool _busy = false;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Admission analysis')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          TextField(controller: _rank, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'All India Rank')),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _busy
                ? null
                : () async {
                    final r = int.tryParse(_rank.text);
                    if (r == null || r < 1) return toast(context, 'Enter a valid rank', error: true);
                    setState(() => _busy = true);
                    final prof = context.session.user;
                    final res = await runAction(context, () => context.api.post<Map<String, dynamic>>('/public/eligibility/analyse', {'rank': r, if (prof != null) 'category_code': 'GEN'}));
                    if (mounted) setState(() { _r = res; _busy = false; });
                  },
            child: const Text('Analyse colleges'),
          ),
          const SizedBox(height: 12),
          if (_r != null && _r!['status'] != 'ok') SectionCard(child: Text(_r!['message'] as String? ?? '')),
          if (_r != null && _r!['status'] == 'ok') ...[
            for (final o in (_r!['options'] as List).cast<Map>())
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Card(
                  child: ListTile(
                    title: Text((o['college'] as Map)['name'] as String, style: const TextStyle(fontWeight: FontWeight.w700)),
                    subtitle: Text('${o['quota_code']} · ${o['category_code']}\n${(o['reasons'] as List).first}'),
                    isThreeLine: true,
                    trailing: StatusChip(o['classification'] as String),
                    onTap: () => context.push('/colleges/${(o['college'] as Map)['slug']}'),
                  ),
                ),
              ),
            if (_r!['upgrade_note'] != null) Text(_r!['upgrade_note'] as String, style: const TextStyle(color: Brand.amber)),
            Text(_r!['disclaimer'] as String, style: const TextStyle(fontSize: 12, color: Brand.ink500)),
          ],
        ]),
      );
}

class CutoffsScreen extends StatelessWidget {
  const CutoffsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Cutoffs')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/public/cutoffs', query: {'page_size': 50, 'sort': 'closing_rank'}),
          builder: (c, d, _) {
            final rows = (d['items'] as List).cast<Map>();
            if (rows.isEmpty) return ListView(children: const [EmptyView(title: 'No published cutoffs yet')]);
            return ListView.separated(
              padding: const EdgeInsets.all(12),
              itemCount: rows.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (_, i) {
                final r = rows[i];
                return ListTile(
                  title: Text((r['college'] as Map)['name'] as String),
                  subtitle: Text('${r['year']} ${r['round']} · ${r['quota_code']} · ${r['category_code']}'),
                  trailing: Text(num0(r['closing_rank'] as num?), style: const TextStyle(fontWeight: FontWeight.w800)),
                );
              },
            );
          },
        ),
      );
}

class SeatMatrixScreen extends StatelessWidget {
  const SeatMatrixScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Seat matrix')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/public/seat-matrix', query: {'page_size': 50}),
          builder: (c, d, _) {
            final rows = (d['items'] as List).cast<Map>();
            return ListView(padding: const EdgeInsets.all(12), children: [
              Text('Seats in view: ${num0(d['total_seats'] as num)}', style: const TextStyle(fontWeight: FontWeight.w700)),
              if (rows.isEmpty) const EmptyView(title: 'No published seat matrix yet'),
              for (final r in rows)
                ListTile(
                  title: Text((r['college'] as Map)['name'] as String),
                  subtitle: Text('${r['year']} ${r['round']} v${r['matrix_version']} · ${r['quota_code']} ${r['category_code']}'),
                  trailing: Text('${r['seats']}', style: const TextStyle(fontWeight: FontWeight.w800)),
                ),
            ]);
          },
        ),
      );
}
