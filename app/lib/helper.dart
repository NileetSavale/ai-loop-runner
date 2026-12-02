import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;

import 'config.dart';

/// The Loop Runner server on this Mac, started by the app itself so nobody needs a terminal.
///
/// The packaged app carries the backend's code (Contents/Resources/backend, see scripts/package-mac.sh). On first
/// launch it makes a Python environment in ~/.loop-runner/venv from the Mac's own python3 and installs the backend's
/// requirements (about a minute, again only when they change), then starts the server in the background. The server
/// keeps running after the app quits, so the admin portal can still use it; the next launch finds it running.
/// Apps opened from Finder don't get the login shell's PATH, so claude, gh, git and npm are found through it.
class Helper {
  static final state = ValueNotifier<HelperState>(const HelperState('Looking for Loop Runner...'));

  static final _home = Platform.environment['HOME'] ?? '';
  static final _dir = '$_home/.loop-runner';
  static bool get _local => Uri.parse(Config.apiUrl).host == 'localhost' || Uri.parse(Config.apiUrl).host == '127.0.0.1';

  static Future<void> start() async {
    if (kIsWeb || !Platform.isMacOS || !_local) return;
    if (await _healthy()) return _set('Loop Runner is running', running: true);
    final backend = '${File(Platform.resolvedExecutable).parent.parent.path}/Resources/backend';
    if (!File('$backend/main.py').existsSync()) {
      return _set('Loop Runner isn\'t running. This build doesn\'t carry it: start it from a terminal.', failed: true);
    }
    try {
      final path = await _loginPath();
      final env = {'PATH': path, 'HOME': _home};
      await Directory(_dir).create(recursive: true);
      await _environment(backend, env);
      _set('Starting Loop Runner...');
      final db = 'sqlite:///$_dir/loop_runner.db';
      // Detached, with its output in a log, so it outlives the app
      await Process.start('/bin/sh', [
        '-c',
        'exec "$_dir/venv/bin/python" -m uvicorn main:app --port ${Uri.parse(Config.apiUrl).port} >> "$_dir/helper.log" 2>&1',
      ], workingDirectory: backend, mode: ProcessStartMode.detached, environment: {
        ...env,
        'ALLOW_ANONYMOUS': 'true',
        'DATABASE_URL': db,
        'PYTHONDONTWRITEBYTECODE': '1',
      });
      for (var i = 0; i < 40; i++) {
        await Future.delayed(const Duration(milliseconds: 500));
        if (await _healthy()) return _set('Loop Runner is running', running: true);
      }
      _set('Loop Runner didn\'t start. See ~/.loop-runner/helper.log', failed: true);
    } catch (e) {
      _set('Couldn\'t start Loop Runner: $e', failed: true);
    }
  }

  /// The Python environment, made or updated when the backend's requirements change.
  static Future<void> _environment(String backend, Map<String, String> env) async {
    final wanted = await File('$backend/requirements.txt').readAsString();
    final stamp = File('$_dir/venv/requirements.txt');
    if (stamp.existsSync() && await stamp.readAsString() == wanted) return;
    _set('Setting up Loop Runner (first launch, about a minute)...');
    await _run('python3', ['-m', 'venv', '$_dir/venv'], env, 'Python 3 is needed (python.org or Homebrew)');
    await _run('$_dir/venv/bin/pip', ['install', '--quiet', '-r', '$backend/requirements.txt'], env,
        'Installing Loop Runner\'s Python packages failed');
    await stamp.writeAsString(wanted);
  }

  static Future<void> _run(String cmd, List<String> args, Map<String, String> env, String what) async {
    final r = await Process.run(cmd, args, environment: env, runInShell: false);
    if (r.exitCode != 0) throw '$what: ${'${r.stderr}'.trim().split('\n').last}';
  }

  static Future<String> _loginPath() async {
    final shell = Platform.environment['SHELL'] ?? '/bin/zsh';
    final r = await Process.run(shell, ['-lc', 'echo \$PATH']);
    final path = '${r.stdout}'.trim();
    return path.isNotEmpty ? path : '/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin';
  }

  static Future<bool> _healthy() async {
    try {
      final r = await http.get(Uri.parse('${Config.apiUrl}/health')).timeout(const Duration(seconds: 2));
      return r.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  /// Opens the admin portal's pairing link in the browser. The token never leaves this Mac any other way.
  static Future<void> connectPortal() async {
    final token = File('$_dir/portal-token');
    if (!token.existsSync()) return _set('Start Loop Runner first: it makes the pairing token.', failed: true);
    final link = 'https://admin.getstampd.org/admin/coding#pair=${(await token.readAsString()).trim()}';
    await Process.run('open', [link]);
  }

  static void _set(String text, {bool running = false, bool failed = false}) =>
      state.value = HelperState(text, running: running, failed: failed);
}

class HelperState {
  const HelperState(this.text, {this.running = false, this.failed = false});
  final String text;
  final bool running;
  final bool failed;
}
