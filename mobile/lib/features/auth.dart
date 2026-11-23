import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/api.dart';
import '../core/session.dart';
import '../core/theme.dart';
import '../widgets/ui.dart';

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});
  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  final _id = TextEditingController();
  final _pw = TextEditingController();
  final _otp = TextEditingController();
  final _mfa = TextEditingController();
  bool _useOtp = false, _busy = false, _otpSent = false;
  String? _error, _mfaToken, _devOtp;

  Future<void> _run(Future<void> Function() fn) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await fn();
    } on ApiException catch (e) {
      setState(() => _error = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _handle(Map<String, dynamic> r) {
    if (r['mfa_required'] == true) setState(() => _mfaToken = r['mfa_token'] as String);
  }

  @override
  Widget build(BuildContext context) {
    final s = context.session;
    return Scaffold(
      body: SafeArea(
        child: ListView(padding: const EdgeInsets.all(24), children: [
          const SizedBox(height: 24),
          const Row(children: [LogoMark(), SizedBox(width: 10), Text('PraveshIQ', style: TextStyle(fontSize: 24, fontWeight: FontWeight.w800))]),
          const SizedBox(height: 28),
          Text(_mfaToken != null ? 'Two-factor verification' : 'Welcome back', style: Theme.of(context).textTheme.headlineSmall?.copyWith(fontWeight: FontWeight.w800)),
          const SizedBox(height: 6),
          const Text('Evidence-based admission planning.', style: TextStyle(color: Brand.ink500)),
          const SizedBox(height: 24),
          if (_mfaToken != null) ...[
            TextField(controller: _mfa, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: 'Authenticator code')),
            const SizedBox(height: 16),
            FilledButton(onPressed: _busy ? null : () => _run(() => s.completeMfa(_mfaToken!, _mfa.text.trim())), child: const Text('Verify')),
          ] else ...[
            SegmentedButton<bool>(
              segments: const [ButtonSegment(value: false, label: Text('Password')), ButtonSegment(value: true, label: Text('One-time code'))],
              selected: {_useOtp},
              onSelectionChanged: (v) => setState(() => _useOtp = v.first),
            ),
            const SizedBox(height: 16),
            TextField(controller: _id, keyboardType: TextInputType.emailAddress, autofillHints: const [AutofillHints.username], decoration: const InputDecoration(labelText: 'Email or mobile number')),
            const SizedBox(height: 12),
            if (!_useOtp) TextField(controller: _pw, obscureText: true, autofillHints: const [AutofillHints.password], decoration: const InputDecoration(labelText: 'Password')),
            if (_useOtp && _otpSent) TextField(controller: _otp, keyboardType: TextInputType.number, decoration: const InputDecoration(labelText: '6-digit code')),
            if (_devOtp != null) Padding(padding: const EdgeInsets.only(top: 8), child: Text('Development code: $_devOtp', style: const TextStyle(color: Brand.amber))),
            const SizedBox(height: 16),
            FilledButton(
              onPressed: _busy
                  ? null
                  : () => _run(() async {
                        if (!_useOtp) {
                          _handle(await s.loginPassword(_id.text.trim(), _pw.text));
                        } else if (!_otpSent) {
                          final r = await s.api.post<Map<String, dynamic>>('/auth/otp/send', {'target': _id.text.trim(), 'purpose': 'login'});
                          setState(() {
                            _otpSent = true;
                            _devOtp = r['dev_otp'] as String?;
                          });
                        } else {
                          _handle(await s.loginOtp(_id.text.trim(), _otp.text.trim()));
                        }
                      }),
              child: _busy ? const SizedBox(height: 20, width: 20, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : Text(!_useOtp ? 'Sign in' : _otpSent ? 'Verify & sign in' : 'Send code'),
            ),
          ],
          if (_error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(_error!, style: const TextStyle(color: Brand.rose))),
          const SizedBox(height: 20),
          TextButton(onPressed: () => context.push('/register'), child: const Text('New here? Create a free account')),
          TextButton(onPressed: () => launchUrl(Uri.parse('$webBase/forgot-password')), child: const Text('Forgot password?')),
        ]),
      ),
    );
  }
}

class RegisterScreen extends StatefulWidget {
  const RegisterScreen({super.key});
  @override
  State<RegisterScreen> createState() => _RegisterScreenState();
}

class _RegisterScreenState extends State<RegisterScreen> {
  final _f = <String, TextEditingController>{for (final k in ['full_name', 'email', 'phone', 'password', 'referral_code']) k: TextEditingController()};
  String _role = 'student';
  bool _terms = false, _privacy = false, _marketing = false, _busy = false;
  String? _error;

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Create account')),
        body: ListView(padding: const EdgeInsets.all(20), children: [
          DropdownButtonFormField<String>(
            initialValue: _role,
            decoration: const InputDecoration(labelText: 'I am a'),
            items: const [DropdownMenuItem(value: 'student', child: Text('Student')), DropdownMenuItem(value: 'parent', child: Text('Parent / guardian'))],
            onChanged: (v) => setState(() => _role = v!),
          ),
          const SizedBox(height: 12),
          for (final e in {'full_name': 'Full name', 'email': 'Email', 'phone': 'Mobile number', 'password': 'Password (10+ chars, letters & numbers)', 'referral_code': 'Referral code (optional)'}.entries)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: TextField(controller: _f[e.key], obscureText: e.key == 'password', decoration: InputDecoration(labelText: e.value)),
            ),
          CheckboxListTile(value: _terms, onChanged: (v) => setState(() => _terms = v!), title: const Text('I agree to the Terms of Use'), contentPadding: EdgeInsets.zero),
          CheckboxListTile(value: _privacy, onChanged: (v) => setState(() => _privacy = v!), title: const Text('I have read the Privacy Policy'), contentPadding: EdgeInsets.zero),
          CheckboxListTile(value: _marketing, onChanged: (v) => setState(() => _marketing = v!), title: const Text('Send me admission updates (optional)'), contentPadding: EdgeInsets.zero),
          if (_error != null) Text(_error!, style: const TextStyle(color: Brand.rose)),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: _busy
                ? null
                : () async {
                    if (!_terms || !_privacy) return setState(() => _error = 'Please accept the Terms and Privacy Policy.');
                    setState(() {
                      _busy = true;
                      _error = null;
                    });
                    try {
                      String? v(String k) => _f[k]!.text.trim().isEmpty ? null : _f[k]!.text.trim();
                      await context.session.register({
                        'full_name': v('full_name') ?? '', 'email': v('email'), 'phone': v('phone'), 'password': _f['password']!.text, 'role': _role,
                        'referral_code': v('referral_code'), 'accept_terms': _terms, 'accept_privacy': _privacy, 'marketing_opt_in': _marketing,
                      });
                    } on ApiException catch (e) {
                      setState(() => _error = e.message);
                    } finally {
                      if (mounted) setState(() => _busy = false);
                    }
                  },
            child: const Text('Create account'),
          ),
        ]),
      );
}
