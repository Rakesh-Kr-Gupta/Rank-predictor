import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/ui.dart';

class MoreScreen extends StatelessWidget {
  const MoreScreen({super.key});
  @override
  Widget build(BuildContext context) {
    final u = context.session.user ?? {};
    final items = [
      ('My profile', Icons.person_outline, '/profile'), ('Documents', Icons.description_outlined, '/documents'), ('Notifications', Icons.notifications_outlined, '/notifications'),
      ('Mentors & appointments', Icons.support_agent, '/mentors'), ('Plans & payments', Icons.workspace_premium_outlined, '/plans'), ('Help & support', Icons.help_outline, '/support'),
      ('Settings & privacy', Icons.settings_outlined, '/settings'),
    ];
    return Scaffold(
      appBar: AppBar(title: const Text('More')),
      body: ListView(padding: const EdgeInsets.all(16), children: [
        Card(child: ListTile(leading: CircleAvatar(child: Text(((u['full_name'] as String?) ?? '?')[0])), title: Text(u['full_name'] as String? ?? ''), subtitle: Text('${u['email'] ?? u['phone'] ?? ''} · ${u['role_name'] ?? ''}'))),
        const SizedBox(height: 12),
        Card(child: Column(children: [for (final i in items) ListTile(leading: Icon(i.$2), title: Text(i.$1), trailing: const Icon(Icons.chevron_right), onTap: () => context.push(i.$3))])),
        const SizedBox(height: 12),
        OutlinedButton.icon(onPressed: () => context.session.logout(), icon: const Icon(Icons.logout), label: const Text('Sign out')),
      ]),
    );
  }
}

class ProfileScreen extends StatefulWidget {
  const ProfileScreen({super.key});
  @override
  State<ProfileScreen> createState() => _ProfileScreenState();
}

class _ProfileScreenState extends State<ProfileScreen> {
  final _c = <String, TextEditingController>{};
  Map<String, dynamic>? _data;
  static const _numeric = {'marks', 'air', 'exam_year', 'class12_pcb_percent', 'budget_per_year_inr'};
  static const _labels = {'full_name': 'Full name', 'exam_year': 'Exam year', 'marks': 'Marks', 'air': 'All India Rank', 'category_code': 'Category code (GEN/OBC/SC/ST/EWS)',
    'domicile_state': 'Domicile state code (e.g. MH)', 'class12_pcb_percent': 'Class 12 PCB %', 'budget_per_year_inr': 'Budget per year (₹)'};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final r = await context.api.get<Map<String, dynamic>>('/me/profile');
    final p = {...(r['profile'] as Map<String, dynamic>), 'full_name': (r['user'] as Map)['full_name']};
    for (final k in _labels.keys) {
      _c[k] = TextEditingController(text: p[k] == null ? '' : '${p[k]}');
    }
    setState(() => _data = r);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('My profile')),
        body: _data == null
            ? const Center(child: CircularProgressIndicator())
            : ListView(padding: const EdgeInsets.all(16), children: [
                LinearProgressIndicator(value: ((_data!['completion'] as Map)['percent'] as int) / 100),
                const SizedBox(height: 6),
                Text('Profile ${(_data!['completion'] as Map)['percent']}% complete'),
                const SizedBox(height: 16),
                for (final e in _labels.entries)
                  Padding(padding: const EdgeInsets.only(bottom: 12), child: TextField(controller: _c[e.key], keyboardType: _numeric.contains(e.key) ? TextInputType.number : TextInputType.text, decoration: InputDecoration(labelText: e.value))),
                FilledButton(
                  onPressed: () async {
                    final body = <String, dynamic>{};
                    for (final e in _c.entries) {
                      final v = e.value.text.trim();
                      body[e.key] = v.isEmpty ? null : _numeric.contains(e.key) ? num.tryParse(v) : (e.key.endsWith('_code') || e.key == 'domicile_state') ? v.toUpperCase() : v;
                    }
                    body.removeWhere((k, v) => k == 'full_name' && v == null);
                    await runAction(context, () => context.api.put<dynamic>('/me/profile', body), success: 'Profile saved');
                    if (context.mounted) await _load();
                  },
                  child: const Text('Save'),
                ),
              ]),
      );
}

class NotificationsScreen extends StatelessWidget {
  const NotificationsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Notifications'), actions: [
          TextButton(onPressed: () => runAction(context, () => context.api.post<dynamic>('/me/notifications/read', {}), success: 'All marked read'), child: const Text('Mark all read')),
        ]),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/me/notifications', query: {'page_size': 50}),
          builder: (c, d, _) {
            final items = (d['items'] as List).cast<Map>();
            if (items.isEmpty) return ListView(children: const [EmptyView(title: 'No notifications', icon: Icons.notifications_none)]);
            return ListView.separated(
              itemCount: items.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (_, i) => ListTile(
                leading: Icon(items[i]['read_at'] == null ? Icons.circle : Icons.check_circle_outline, size: 14, color: items[i]['read_at'] == null ? Brand.royal : Brand.ink500),
                title: Text(items[i]['title'] as String, style: const TextStyle(fontWeight: FontWeight.w600)),
                subtitle: Text('${items[i]['body']}\n${fmtDateTime(items[i]['created_at'] as String)}'),
                isThreeLine: true,
              ),
            );
          },
        ),
      );
}

class MentorsScreen extends StatelessWidget {
  const MentorsScreen({super.key});
  @override
  Widget build(BuildContext context) => DefaultTabController(
        length: 2,
        child: Scaffold(
          appBar: AppBar(title: const Text('Mentors'), bottom: const TabBar(tabs: [Tab(text: 'Find a mentor'), Tab(text: 'My appointments')])),
          body: TabBarView(children: [
            AsyncView<Map<String, dynamic>>(
              load: () => context.api.get('/public/mentors'),
              builder: (c, d, _) => ListView(padding: const EdgeInsets.all(16), children: [
                if ((d['items'] as List).isEmpty) const EmptyView(title: 'No verified mentors listed yet'),
                for (final m in (d['items'] as List).cast<Map>())
                  Card(child: ListTile(title: Text(m['name'] as String), subtitle: Text(m['headline'] as String), trailing: Text(m['session_price_paise'] == 0 ? 'Free' : paise(m['session_price_paise'] as num)), onTap: () => c.push('/mentors/${m['user_id']}'))),
              ]),
            ),
            AsyncView<List<dynamic>>(
              load: () => context.api.get('/me/bookings'),
              builder: (c, d, reload) => ListView(padding: const EdgeInsets.all(16), children: [
                if (d.isEmpty) const EmptyView(title: 'No appointments yet'),
                for (final b in d.cast<Map>())
                  Card(
                    child: ListTile(
                      title: Text('${b['mentor_name']} · ${fmtDateTime(b['starts_at'] as String)}'),
                      subtitle: Text(b['topic'] as String? ?? ''),
                      trailing: StatusChip(b['status'] as String),
                      onTap: b['meeting_url'] != null ? () => launchUrl(Uri.parse(b['meeting_url'] as String), mode: LaunchMode.externalApplication) : null,
                    ),
                  ),
              ]),
            ),
          ]),
        ),
      );
}

class MentorDetailScreen extends StatelessWidget {
  const MentorDetailScreen({super.key, required this.id});
  final String id;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Mentor')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/public/mentors/$id'),
          builder: (c, d, reload) {
            final m = d['mentor'] as Map;
            final slots = (d['open_slots'] as List).cast<Map>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              Text(m['name'] as String, style: Theme.of(c).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
              Text(m['headline'] as String),
              const SizedBox(height: 8),
              if (m['bio'] != null) Text(m['bio'] as String),
              const SizedBox(height: 16),
              SectionCard(title: 'Open slots', child: Column(children: [
                if (slots.isEmpty) const Text('No open slots right now.'),
                for (final s in slots)
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(fmtDateTime(s['starts_at'] as String)),
                    trailing: FilledButton(
                      onPressed: () async {
                        final b = await runAction(c, () => c.api.post<Map<String, dynamic>>('/me/bookings', {'slot_id': s['id']}));
                        if (b == null || !c.mounted) return;
                        if (b['status'] == 'confirmed') {
                          toast(c, 'Session booked');
                          reload();
                        } else {
                          await launchUrl(Uri.parse('$webBase/app/checkout?booking=${b['id']}'), mode: LaunchMode.externalApplication);
                        }
                      },
                      child: const Text('Book'),
                    ),
                  ),
              ])),
            ]);
          },
        ),
      );
}

class PlansScreen extends StatelessWidget {
  const PlansScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Plans & payments')),
        body: AsyncView<List<dynamic>>(
          load: () => context.api.get('/public/plans'),
          builder: (c, plans, _) => ListView(padding: const EdgeInsets.all(16), children: [
            Text('Current: ${((c.session.user?['entitlements'] as Map?)?['plan_codes'] as List?)?.join(', ') ?? 'free'}', style: const TextStyle(fontWeight: FontWeight.w700)),
            const SizedBox(height: 12),
            for (final p in plans.cast<Map>().where((p) => (p['price_paise'] as num) > 0))
              Padding(
                padding: const EdgeInsets.only(bottom: 10),
                child: SectionCard(
                  title: p['name'] as String,
                  trailing: Text('${paise(p['price_paise'] as num)} + GST', style: const TextStyle(fontWeight: FontWeight.w800)),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    for (final f in (p['features'] as List)) Text('• $f'),
                    const SizedBox(height: 8),
                    // Payment runs in the secure web checkout (Razorpay), then the app refreshes entitlements.
                    FilledButton(onPressed: () => launchUrl(Uri.parse('$webBase/app/checkout?plan=${p['code']}'), mode: LaunchMode.externalApplication), child: const Text('Choose plan')),
                  ]),
                ),
              ),
            OutlinedButton(onPressed: () => c.push('/payments'), child: const Text('Orders & invoices')),
            TextButton(onPressed: () async { await c.session.reloadMe(); if (c.mounted) toast(c, 'Plan status refreshed'); }, child: const Text('I completed a payment — refresh')),
          ]),
        ),
      );
}

class PaymentsScreen extends StatelessWidget {
  const PaymentsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Orders')),
        body: AsyncView<List<dynamic>>(
          load: () => context.api.get('/me/orders'),
          builder: (c, d, _) => ListView(padding: const EdgeInsets.all(16), children: [
            if (d.isEmpty) const EmptyView(title: 'No orders yet'),
            for (final o in d.cast<Map>()) Card(child: ListTile(title: Text(o['description'] as String), subtitle: Text(fmtDate(o['created_at'] as String)), trailing: Column(mainAxisSize: MainAxisSize.min, children: [Text(paise(o['total_paise'] as num)), StatusChip(o['status'] as String)]))),
          ]),
        ),
      );
}

class SupportScreen extends StatefulWidget {
  const SupportScreen({super.key});
  @override
  State<SupportScreen> createState() => _SupportScreenState();
}

class _SupportScreenState extends State<SupportScreen> {
  int _ver = 0;
  final _subject = TextEditingController(), _body = TextEditingController();
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Help & support')),
        body: ListView(padding: const EdgeInsets.all(16), children: [
          SectionCard(title: 'New ticket', child: Column(children: [
            TextField(controller: _subject, decoration: const InputDecoration(labelText: 'Subject')),
            const SizedBox(height: 10),
            TextField(controller: _body, minLines: 3, maxLines: 6, decoration: const InputDecoration(labelText: 'Describe the issue')),
            const SizedBox(height: 10),
            FilledButton(
              onPressed: () async {
                final r = await runAction(context, () => context.api.post<dynamic>('/me/tickets', {'subject': _subject.text, 'body': _body.text, 'category': 'general'}), success: 'Ticket created');
                if (r != null) setState(() { _subject.clear(); _body.clear(); _ver++; });
              },
              child: const Text('Submit'),
            ),
          ])),
          const SizedBox(height: 12),
          SizedBox(
            height: 400,
            child: AsyncView<List<dynamic>>(
              key: ValueKey(_ver),
              load: () => context.api.get('/me/tickets'),
              builder: (c, d, _) => ListView(children: [for (final t in d.cast<Map>()) ListTile(title: Text(t['subject'] as String), trailing: StatusChip(t['status'] as String))]),
            ),
          ),
        ]),
      );
}

class SettingsScreen extends StatelessWidget {
  const SettingsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Settings & privacy')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/me/privacy'),
          builder: (c, d, reload) {
            final consents = (d['consents'] as Map).cast<String, dynamic>();
            bool granted(String k) => (consents[k] as Map?)?['granted'] == true;
            Future<void> set(String k, bool v) async {
              await runAction(c, () => c.api.post<dynamic>('/me/privacy/consents', {'purpose': k, 'granted': v}));
              reload();
            }
            return ListView(padding: const EdgeInsets.all(16), children: [
              SectionCard(title: 'Consents', child: Column(children: [
                SwitchListTile(contentPadding: EdgeInsets.zero, value: granted('ai_memory'), onChanged: (v) => set('ai_memory', v), title: const Text('Let the AI mentor remember my preferences')),
                SwitchListTile(contentPadding: EdgeInsets.zero, value: granted('whatsapp'), onChanged: (v) => set('whatsapp', v), title: const Text('WhatsApp reminders')),
                SwitchListTile(contentPadding: EdgeInsets.zero, value: granted('marketing'), onChanged: (v) => set('marketing', v), title: const Text('Product updates')),
              ])),
              const SizedBox(height: 12),
              SectionCard(title: 'Your data', child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                OutlinedButton(onPressed: () async { await runAction(c, () => c.api.post<dynamic>('/me/privacy/requests', {'request_type': 'export'}), success: 'Export requested — download it from the web dashboard.'); reload(); }, child: const Text('Request a copy of my data')),
                const SizedBox(height: 8),
                OutlinedButton(
                  style: OutlinedButton.styleFrom(foregroundColor: Brand.rose),
                  onPressed: () async {
                    if (await confirmDialog(c, 'Delete my account and data?', body: 'Our team will erase your profile, documents and conversations. Tax invoices are retained as required by law.', danger: true, ok: 'Request deletion')) {
                      if (c.mounted) await runAction(c, () => c.api.post<dynamic>('/me/privacy/requests', {'request_type': 'erasure'}), success: 'Deletion requested');
                      reload();
                    }
                  },
                  child: const Text('Delete my account'),
                ),
                for (final r in (d['requests'] as List).cast<Map>()) KV(humanize(r['request_type'] as String), humanize(r['status'] as String)),
              ])),
              const SizedBox(height: 12),
              SectionCard(title: 'Security', child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                OutlinedButton(onPressed: () async { await runAction(c, () => c.api.post<dynamic>('/auth/sessions/revoke-all')); if (c.mounted) await c.session.logout(); }, child: const Text('Sign out of all devices')),
                TextButton(onPressed: () => launchUrl(Uri.parse('$webBase/app/settings/account')), child: const Text('Password & two-factor settings (web)')),
              ])),
            ]);
          },
        ),
      );
}

String apiErrorText(Object e) => e is ApiException ? e.message : 'Something went wrong.';
