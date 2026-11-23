import 'dart:io';

import 'package:dio/dio.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter_tts/flutter_tts.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:speech_to_text/speech_to_text.dart';

import '../core/api.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/ui.dart';

// ---------------------------------------------------------------- AI mentor ----
class MentorChatScreen extends StatefulWidget {
  const MentorChatScreen({super.key});
  @override
  State<MentorChatScreen> createState() => _MentorChatScreenState();
}

class _MentorChatScreenState extends State<MentorChatScreen> {
  final _msgs = <Map<String, dynamic>>[];
  final _text = TextEditingController();
  final _scroll = ScrollController();
  final _speech = SpeechToText();
  final _tts = FlutterTts();
  int? _conv;
  bool _busy = false, _listening = false;

  Future<void> _send([String? preset]) async {
    final t = (preset ?? _text.text).trim();
    if (t.isEmpty || _busy) return;
    _text.clear();
    setState(() {
      _msgs.add({'role': 'user', 'content': t});
      _busy = true;
    });
    try {
      final r = await context.api.post<Map<String, dynamic>>('/me/ai/ask', {'message': t, 'conversation_id': ?_conv});
      setState(() {
        _conv = r['conversation_id'] as int;
        _msgs.add(r['message'] as Map<String, dynamic>);
      });
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message, error: true);
    } finally {
      if (mounted) setState(() => _busy = false);
      await Future<void>.delayed(const Duration(milliseconds: 50));
      if (_scroll.hasClients) _scroll.animateTo(_scroll.position.maxScrollExtent, duration: const Duration(milliseconds: 300), curve: Curves.easeOut);
    }
  }

  Future<void> _voice() async {
    if (_listening) {
      await _speech.stop();
      return setState(() => _listening = false);
    }
    final ok = await _speech.initialize(onStatus: (s) { if (s == 'done' || s == 'notListening') setState(() => _listening = false); });
    if (!ok) {
      if (mounted) toast(context, 'Voice input is not available on this device.', error: true);
      return;
    }
    setState(() => _listening = true);
    await _speech.listen(onResult: (r) => setState(() => _text.text = r.recognizedWords), listenOptions: SpeechListenOptions(partialResults: true));
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('AI mentor'), actions: [IconButton(tooltip: 'New chat', onPressed: () => setState(() { _msgs.clear(); _conv = null; }), icon: const Icon(Icons.add_comment_outlined))]),
        body: Column(children: [
          Expanded(
            child: _msgs.isEmpty
                ? ListView(padding: const EdgeInsets.all(16), children: [
                    const EmptyView(icon: Icons.smart_toy_outlined, title: 'Ask anything about your admission', body: 'English, हिन्दी or Hinglish. Answers use verified data and cite sources.'),
                    for (final s in ['Mere 600 marks pe kitni rank aayegi?', 'Which colleges match my profile?', 'What documents am I missing?'])
                      Padding(padding: const EdgeInsets.only(bottom: 8), child: OutlinedButton(onPressed: () => _send(s), child: Text(s))),
                  ])
                : ListView.builder(
                    controller: _scroll,
                    padding: const EdgeInsets.all(12),
                    itemCount: _msgs.length + (_busy ? 1 : 0),
                    itemBuilder: (c, i) {
                      if (i == _msgs.length) return const Padding(padding: EdgeInsets.all(12), child: Text('Checking verified data…', style: TextStyle(color: Brand.ink500)));
                      final m = _msgs[i];
                      final mine = m['role'] == 'user';
                      final cites = ((m['citations'] as List?) ?? const []).cast<Map>();
                      return Align(
                        alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
                        child: Container(
                          margin: const EdgeInsets.only(bottom: 10),
                          padding: const EdgeInsets.all(12),
                          constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(c).width * .85),
                          decoration: BoxDecoration(color: mine ? Brand.royal : Colors.white, borderRadius: BorderRadius.circular(16), border: mine ? null : Border.all(color: const Color(0xFFE2E5F0))),
                          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            SelectableText((m['content'] as String).replaceAll('**', '').replaceAll('_', ''), style: TextStyle(color: mine ? Colors.white : Brand.ink900)),
                            if (!mine && m['mode'] == 'tools_only') const Padding(padding: EdgeInsets.only(top: 6), child: StatusChip('data_lookup')),
                            if (cites.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 6), child: Text('Sources: ${cites.map((x) => '${x['title']}${x['year'] != null ? ' (${x['year']})' : ''}').join('; ')}', style: const TextStyle(fontSize: 11, color: Brand.ink500))),
                            if (!mine)
                              Row(children: [
                                IconButton(tooltip: 'Helpful', iconSize: 18, onPressed: () => runAction(c, () => c.api.post<dynamic>('/me/ai/messages/${m['id']}/feedback', {'value': 1}), success: 'Thanks!'), icon: const Icon(Icons.thumb_up_alt_outlined)),
                                IconButton(tooltip: 'Not helpful', iconSize: 18, onPressed: () => runAction(c, () => c.api.post<dynamic>('/me/ai/messages/${m['id']}/feedback', {'value': -1}), success: 'Thanks for the feedback'), icon: const Icon(Icons.thumb_down_alt_outlined)),
                                IconButton(tooltip: 'Read aloud', iconSize: 18, onPressed: () => _tts.speak((m['content'] as String).replaceAll(RegExp(r'[*_#>`]'), '')), icon: const Icon(Icons.volume_up_outlined)),
                              ]),
                          ]),
                        ),
                      );
                    },
                  ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(8, 4, 8, 8),
              child: Row(children: [
                IconButton(tooltip: 'Voice input', onPressed: _voice, icon: Icon(_listening ? Icons.stop_circle_outlined : Icons.mic_none, color: _listening ? Brand.rose : null)),
                Expanded(child: TextField(controller: _text, minLines: 1, maxLines: 4, textInputAction: TextInputAction.send, onSubmitted: (_) => _send(), decoration: const InputDecoration(hintText: 'Type your question…'))),
                const SizedBox(width: 6),
                IconButton.filled(tooltip: 'Send', onPressed: _busy ? null : _send, icon: const Icon(Icons.send)),
              ]),
            ),
          ),
          const Padding(padding: EdgeInsets.only(bottom: 6), child: Text('The mentor never guarantees admission. Confirm with official notices.', style: TextStyle(fontSize: 10, color: Brand.ink500))),
        ]),
      );
}

// ---------------------------------------------------------------- documents ----
class DocumentsScreen extends StatefulWidget {
  const DocumentsScreen({super.key});
  @override
  State<DocumentsScreen> createState() => _DocumentsScreenState();
}

class _DocumentsScreenState extends State<DocumentsScreen> {
  final _key = GlobalKey<State>();
  double? _progress;
  int _ver = 0;

  Future<void> _upload(String docType, String path, String name) async {
    final api = context.api;
    final file = File(path);
    if (await file.length() > 10 * 1024 * 1024) {
      if (mounted) toast(context, 'File is larger than 10 MB.', error: true);
      return;
    }
    setState(() => _progress = 0);
    try {
      final form = FormData.fromMap({'doc_type': docType, 'file': await MultipartFile.fromFile(path, filename: name)});
      await api.request<dynamic>('POST', '/me/documents', body: form, onSendProgress: (s, t) => setState(() => _progress = t > 0 ? s / t : null));
      if (mounted) toast(context, 'Uploaded. Checks are running.');
    } on ApiException catch (e) {
      if (mounted) toast(context, e.message, error: true);
    } finally {
      if (mounted) setState(() { _progress = null; _ver++; });
    }
  }

  Future<void> _pickAndUpload(Map<String, String> types) async {
    final type = await showModalBottomSheet<String>(context: context, showDragHandle: true, builder: (c) => ListView(children: [for (final e in types.entries) ListTile(title: Text(e.value), onTap: () => Navigator.pop(c, e.key))]));
    if (type == null || !mounted) return;
    final src = await showModalBottomSheet<String>(context: context, showDragHandle: true, builder: (c) => Wrap(children: [
          ListTile(leading: const Icon(Icons.photo_camera_outlined), title: const Text('Take photo'), onTap: () => Navigator.pop(c, 'camera')),
          ListTile(leading: const Icon(Icons.photo_library_outlined), title: const Text('Choose from gallery'), onTap: () => Navigator.pop(c, 'gallery')),
          ListTile(leading: const Icon(Icons.picture_as_pdf_outlined), title: const Text('Choose PDF'), onTap: () => Navigator.pop(c, 'file')),
        ]));
    if (src == null) return;
    if (src == 'file') {
      final files = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png', 'webp']);
      if (files.isNotEmpty && files.first.path != null) await _upload(type, files.first.path!, files.first.name);
    } else {
      final img = await ImagePicker().pickImage(source: src == 'camera' ? ImageSource.camera : ImageSource.gallery, imageQuality: 88, maxWidth: 2400);
      if (img != null) await _upload(type, img.path, img.name);
    }
  }

  @override
  Widget build(BuildContext context) => AsyncView<Map<String, dynamic>>(
        key: ValueKey(_ver),
        load: () => context.api.get('/me/documents'),
        builder: (c, d, reload) {
          final types = (d['types'] as Map).cast<String, String>();
          final docs = (d['documents'] as List).cast<Map>();
          return Scaffold(
            key: _key,
            appBar: AppBar(title: const Text('Documents')),
            floatingActionButton: FloatingActionButton.extended(onPressed: _progress != null ? null : () => _pickAndUpload(types), icon: const Icon(Icons.upload_file), label: const Text('Upload')),
            body: ListView(padding: const EdgeInsets.all(16), children: [
              if (_progress != null) LinearProgressIndicator(value: _progress),
              const Text('Automatic checks help you catch problems early. A trained reviewer confirms — automated checks are never official verification.', style: TextStyle(color: Brand.ink500)),
              const SizedBox(height: 12),
              if (docs.isEmpty) const EmptyView(title: 'No documents yet', body: 'Start with your scorecard, marksheets, ID proof, photo and signature.'),
              for (final doc in docs)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: SectionCard(
                    title: types[doc['doc_type']] ?? doc['doc_type'] as String,
                    trailing: StatusChip(doc['status'] as String),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text('${doc['filename']} · ${fmtDate(doc['created_at'] as String)}', style: const TextStyle(color: Brand.ink500, fontSize: 12)),
                      for (final ch in (doc['checks'] as List).cast<Map>()) Padding(padding: const EdgeInsets.only(top: 6), child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [StatusChip(ch['status'] as String), const SizedBox(width: 8), Expanded(child: Text(ch['message'] as String))])),
                      if (doc['reviewer_comment'] != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text('Reviewer: ${doc['reviewer_comment']}', style: const TextStyle(fontWeight: FontWeight.w600))),
                      Align(
                        alignment: Alignment.centerRight,
                        child: TextButton.icon(
                          onPressed: () async {
                            if (await confirmDialog(c, 'Delete document?', danger: true, ok: 'Delete') && c.mounted) {
                              await runAction(c, () => c.api.delete<dynamic>('/me/documents/${doc['id']}'), success: 'Deleted');
                              reload();
                            }
                          },
                          icon: const Icon(Icons.delete_outline),
                          label: const Text('Delete'),
                        ),
                      ),
                    ]),
                  ),
                ),
              const SizedBox(height: 80),
            ]),
          );
        },
      );
}

// ---------------------------------------------------------------- counselling ----
class CounsellingScreen extends StatefulWidget {
  const CounsellingScreen({super.key});
  @override
  State<CounsellingScreen> createState() => _CounsellingScreenState();
}

class _CounsellingScreenState extends State<CounsellingScreen> {
  int _ver = 0;
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Counselling')),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: () async {
            final ok = await runAction(context, () => context.api.post<dynamic>('/me/counselling', {'authority_code': 'MCC', 'course_code': 'MBBS', 'year': DateTime.now().year}), success: 'Tracking MCC counselling');
            if (ok != null) setState(() => _ver++);
          },
          icon: const Icon(Icons.add),
          label: const Text('Track MCC'),
        ),
        body: AsyncView<List<dynamic>>(
          key: ValueKey(_ver),
          load: () => context.api.get('/me/counselling'),
          builder: (c, cases, reload) => ListView(padding: const EdgeInsets.all(16), children: [
            if (cases.isEmpty) const EmptyView(title: 'No counselling tracked yet', body: 'Track the counselling processes you register for.'),
            for (final k in cases.cast<Map>())
              Padding(
                padding: const EdgeInsets.only(bottom: 12),
                child: SectionCard(
                  title: '${k['authority_code']} · ${k['course_code']} · ${k['year']}',
                  trailing: StatusChip(k['stage'] as String),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    for (final s in (k['stages'] as List).cast<Map>())
                      Row(children: [Icon(s['done'] == true ? Icons.check_circle : Icons.radio_button_unchecked, size: 18, color: s['done'] == true ? Brand.emerald : Brand.ink500), const SizedBox(width: 8), Text(s['label'] as String)]),
                    const Divider(),
                    for (final a in (k['next_actions'] as List)) Text('• $a'),
                    for (final dl in (k['upcoming_deadlines'] as List).cast<Map>()) Text('⏰ ${dl['title']} — ${fmtDateTime(dl['ends_at'] as String)}', style: const TextStyle(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 8),
                    Wrap(spacing: 8, children: [
                      OutlinedButton(
                        onPressed: () async {
                          final stages = (k['stages'] as List).cast<Map>();
                          final v = await showModalBottomSheet<String>(context: c, showDragHandle: true, builder: (b) => ListView(children: [for (final s in stages) ListTile(title: Text(s['label'] as String), onTap: () => Navigator.pop(b, s['key'] as String))]));
                          if (v != null && c.mounted) {
                            await runAction(c, () => c.api.patch<dynamic>('/me/counselling/${k['id']}', {'stage': v}), success: 'Updated');
                            reload();
                          }
                        },
                        child: const Text('Update stage'),
                      ),
                      OutlinedButton(onPressed: () => c.push('/choice-lists'), child: const Text('Choice lists')),
                    ]),
                  ]),
                ),
              ),
            const SizedBox(height: 80),
          ]),
        ),
      );
}

class ChoiceListsScreen extends StatelessWidget {
  const ChoiceListsScreen({super.key});
  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Choice lists')),
        body: AsyncView<Map<String, dynamic>>(
          load: () => context.api.get('/me/choice-lists'),
          builder: (c, d, _) {
            final lists = (d['lists'] as List).cast<Map>();
            return ListView(padding: const EdgeInsets.all(16), children: [
              const Text('Build and reorder lists on the web dashboard for the full simulator. Here you can review them on the go.', style: TextStyle(color: Brand.ink500)),
              if (lists.isEmpty) const EmptyView(title: 'No choice lists yet'),
              for (final l in lists)
                Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: SectionCard(title: l['name'] as String, trailing: StatusChip(l['status'] as String), child: Column(children: [
                    for (final i in (l['items'] as List).cast<Map>().take(30)) KV('${i['position']}. ${(i['college'] as Map?)?['name'] ?? ''}', '${i['quota_code']}'),
                  ])),
                ),
            ]);
          },
        ),
      );
}

typedef Json = Map<String, dynamic>;
