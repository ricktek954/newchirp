import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:newchirp/services/module_sandbox.dart';

import 'chirp_test_source.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('only systems without a sandbox refuse a module', () {
    expect(moduleSandboxRefusal(SandboxPlatform.windows), isNull);
    expect(
      moduleSandboxRefusal(SandboxPlatform.other),
      contains('cannot run that module in a sandbox'),
    );
    expect(moduleSandboxRefusal(SandboxPlatform.macos), isNull);
    expect(moduleSandboxRefusal(SandboxPlatform.linux), isNull);
    expect(moduleSandboxBubblewrapMessage, contains('bubblewrap'));
    expect(canLoadChirpModules(SandboxPlatform.windows), isTrue);
    expect(canLoadChirpModules(SandboxPlatform.other), isFalse);
    expect(canLoadChirpModules(SandboxPlatform.macos), isTrue);
    expect(canLoadChirpModules(SandboxPlatform.linux), isTrue);
  });

  test('rejects sandbox paths that could escape the profile', () {
    expect(isSafeSandboxPath('/tmp/newchirp-ok'), isTrue);
    expect(isSafeSandboxPath('/tmp/has"quote'), isFalse);
    expect(isSafeSandboxPath('/tmp/../etc'), isFalse);
    expect(isSafeSandboxPath('/'), isFalse);
    expect(isSafeSandboxPath('relative/path'), isFalse);
    expect(isSafeSandboxPath('/tmp/foo (1)'), isFalse);
    expect(isSafeSandboxPath('/tmp/foo\\bar'), isFalse);
  });

  test('does not treat the home folder as an allow root', () {
    expect(isSafeAllowRoot('/Users/randy', home: '/Users/randy'), isFalse);
    expect(isSafeAllowRoot('/Users', home: '/Users/randy'), isFalse);
    expect(isSafeAllowRoot('/home/randy', home: '/home/randy'), isFalse);
    expect(isSafeAllowRoot('/Volumes/Radio', home: '/Users/randy'), isFalse);
    expect(
      isSafeAllowRoot('/Users/randy/project/chirp', home: '/Users/randy'),
      isTrue,
    );
  });

  test('serial allows one radio device', () {
    expect(
      isSafeSerialPort(SandboxPlatform.macos, '/dev/cu.usbserial-110'),
      isTrue,
    );
    expect(
      isSafeSerialPort(SandboxPlatform.macos, '/dev/tty.usbserial-10'),
      isTrue,
    );
    expect(isSafeSerialPort(SandboxPlatform.macos, '/dev/disk0'), isFalse);
    expect(isSafeSerialPort(SandboxPlatform.linux, '/dev/ttyUSB0'), isTrue);
    expect(isSafeSerialPort(SandboxPlatform.linux, '/dev/ttyACM1'), isTrue);
    expect(isSafeSerialPort(SandboxPlatform.linux, '/dev/sda'), isFalse);
    expect(isSafeSerialPort(SandboxPlatform.windows, 'COM3'), isTrue);
    expect(isSafeSerialPort(SandboxPlatform.windows, 'COM123'), isTrue);
    expect(isSafeSerialPort(SandboxPlatform.windows, 'COM0'), isFalse);
    expect(isSafeSerialPort(SandboxPlatform.windows, r'\\.\COM3'), isFalse);
    expect(isSafeSerialPort(SandboxPlatform.windows, 'LPT1'), isFalse);
    expect(isSafeSerialPort(SandboxPlatform.windows, 'COM3:'), isFalse);
  });

  test('Windows sandbox paths reject anything but plain drive paths', () {
    expect(
      isSafeWindowsSandboxPath(r'C:\Users\r\AppData\Local\Temp\x'),
      isTrue,
    );
    expect(isSafeWindowsSandboxPath(r'C:\'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:'), isFalse);
    expect(isSafeWindowsSandboxPath(r'relative\path'), isFalse);
    expect(isSafeWindowsSandboxPath(r'\\server\share\x'), isFalse);
    expect(isSafeWindowsSandboxPath(r'\\?\C:\x'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:\tmp\..\Users'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:\tmp\.\x'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:\tmp\\x'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:\tmp/x'), isFalse);
    expect(isSafeWindowsSandboxPath('C:\\tmp\\a"b'), isFalse);
    expect(isSafeWindowsSandboxPath('C:\\tmp\\a\nb'), isFalse);
    expect(isSafeWindowsSandboxPath(r'C:\tmp\a|b'), isFalse);
    expect(
      windowsSeparators('C:\\run/chirp_bridge.py'),
      r'C:\run\chirp_bridge.py',
    );
  });

  test('Windows profile folder and its parents are never shared', () {
    const profile = r'C:\Users\Randy';
    expect(windowsRootExposesProfile(r'C:\Users\Randy', profile), isTrue);
    expect(windowsRootExposesProfile(r'c:\users', profile), isTrue);
    expect(
      windowsRootExposesProfile(
        r'C:\Users\Randy\AppData\Local\Temp\run',
        profile,
      ),
      isFalse,
    );
    expect(windowsRootExposesProfile(r'C:\Users\RandyX', profile), isFalse);
    expect(
      windowsRootExposesProfile(r'C:\Program Files\NewChirp', profile),
      isFalse,
    );
    expect(
      () => windowsSandboxArguments(
        launcher: r'C:\run\newchirp_win_sandbox.py',
        workDir: r'C:\Temp\newchirp-module-1',
        python: r'C:\Program Files\NewChirp\python\python.exe',
        readRoots: [r'C:\Users'],
        readOnlyFiles: const [],
        readWriteFiles: const [],
        serialPort: null,
        pythonArguments: const [],
        profile: profile,
      ),
      throwsA(isA<ModuleSandboxException>()),
    );
  });

  test('Windows launcher arguments grant only the listed paths', () {
    final args = windowsSandboxArguments(
      launcher: r'C:\Temp\newchirp-run-1\newchirp_win_sandbox.py',
      workDir: r'C:\Temp\newchirp-module-1',
      python: r'C:\Program Files\NewChirp\python\python.exe',
      readRoots: [
        r'C:\Program Files\NewChirp\python',
        r'C:\Program Files\NewChirp\chirp',
        r'C:\Program Files\NewChirp\python',
      ],
      readOnlyFiles: [r'C:\Temp\newchirp-run-1\channels.json'],
      readWriteFiles: [r'C:\Temp\newchirp-run-1\radio.img'],
      serialPort: 'COM4',
      pythonArguments: [r'C:\Temp\newchirp-run-1\chirp_bridge.py', 'download'],
      profile: r'C:\Users\Randy',
    );
    expect(args.sublist(0, 5), [
      '-I',
      '-B',
      r'C:\Temp\newchirp-run-1\newchirp_win_sandbox.py',
      '--work',
      r'C:\Temp\newchirp-module-1',
    ]);
    expect(args.where((a) => a == '--read-root').length, 2);
    expect(
      args,
      containsAllInOrder(['--write-file', r'C:\Temp\newchirp-run-1\radio.img']),
    );
    expect(args, containsAllInOrder(['--port', 'COM4', '--']));
    final separator = args.indexOf('--');
    expect(args.sublist(separator + 1), [
      r'C:\Program Files\NewChirp\python\python.exe',
      r'C:\Temp\newchirp-run-1\chirp_bridge.py',
      'download',
    ]);
    expect(
      () => windowsSandboxArguments(
        launcher: r'C:\run\l.py',
        workDir: r'C:\Temp\w',
        python: r'C:\p\python.exe',
        readRoots: const [],
        readOnlyFiles: const [],
        readWriteFiles: const [],
        serialPort: r'\\.\PhysicalDrive0',
        pythonArguments: const [],
      ),
      throwsA(isA<ModuleSandboxException>()),
    );
  });

  test('Windows launcher environment drops the user environment', () {
    final env = windowsLauncherEnvironment(r'C:\Temp\w', {
      'SystemRoot': r'D:\Windows',
      'APPDATA': r'C:\Users\Randy\AppData\Roaming',
      'PYTHONPATH': r'C:\evil',
    });
    expect(env['SystemRoot'], r'D:\Windows');
    expect(env['TEMP'], r'C:\Temp\w');
    expect(env['PATH'], r'D:\Windows\System32');
    expect(env.containsKey('APPDATA'), isFalse);
    expect(env.containsKey('PYTHONPATH'), isFalse);
  });

  test('macOS profile blocks home and the network', () {
    final profile = macosSeatbeltProfile(
      workDir: '/var/folders/zz/T/newchirp-module-test',
      python: '/opt/homebrew/opt/python@3.15/bin/python3.15',
      pythonRoots: [
        '/opt/homebrew/Cellar/python@3.15/3.15.0/Frameworks/Python.framework/Versions/3.15',
      ],
      chirpSource: '/Users/randy/AI Projects/newchirp/build_support/chirp',
      driverDir: null,
      readOnlyFiles: [
        '/var/folders/zz/T/bridge.py',
        '/var/folders/zz/T/wheel.whl',
      ],
      readWriteFiles: [
        '/Users/randy/Library/Application Support/NewChirp/images/FT.img',
      ],
      serialPort: '/dev/cu.usbserial-110',
      home: '/Users/randy',
    );

    expect(profile, contains('(deny network*)'));
    expect(profile, contains('(subpath "/Users")'));
    expect(profile, contains('(subpath "/Volumes")'));
    expect(
      profile,
      contains('(subpath "/var/folders/zz/T/newchirp-module-test")'),
    );
    expect(profile, contains('(literal "/dev/cu.usbserial-110")'));
    expect(profile, contains('(literal "/dev/null")'));
    expect(profile, isNot(contains('(subpath "/Users/randy")')));
    expect(
      profile.indexOf('(deny file-read*'),
      lessThan(
        profile.indexOf(
          '(subpath "/Users/randy/AI Projects/newchirp/build_support/chirp")',
        ),
      ),
    );
    expect(
      profile.indexOf('(deny network*)'),
      greaterThan(
        profile.indexOf('(subpath "/var/folders/zz/T/newchirp-module-test")'),
      ),
    );
  });

  test('macOS profile refuses the home folder and a broken path', () {
    expect(
      () => macosSeatbeltProfile(
        workDir: '/var/folders/zz/T/newchirp-module-test',
        python: '/usr/bin/python3',
        pythonRoots: ['/usr'],
        chirpSource: '/Users/randy',
        driverDir: null,
        readOnlyFiles: const [],
        readWriteFiles: const [],
        serialPort: null,
        home: '/Users/randy',
      ),
      throwsA(isA<ModuleSandboxException>()),
    );
    expect(
      () => macosSeatbeltProfile(
        workDir: '/var/folders/zz/T/newchirp-module-test',
        python: '/usr/bin/python3',
        pythonRoots: ['/usr'],
        chirpSource: '/Users/randy/project/chirp',
        driverDir: null,
        readOnlyFiles: const ['/tmp/evil" (allow network*)'],
        readWriteFiles: const [],
        serialPort: null,
        home: '/Users/randy',
      ),
      throwsA(isA<ModuleSandboxException>()),
    );
  });

  test('linux bubblewrap drops the network and does not bind home', () {
    final args = linuxBubblewrapArguments(
      workDir: '/tmp/newchirp-module-test',
      python: '/usr/bin/python3',
      pythonRoots: ['/usr'],
      chirpSource: '/home/randy/src/chirp',
      driverDir: null,
      readOnlyFiles: ['/tmp/bridge.py'],
      readWriteFiles: ['/home/randy/.config/newchirp/images/FT.img'],
      serialPort: '/dev/ttyUSB0',
      pythonArguments: [
        '/tmp/bridge.py',
        '--module',
        '/tmp/newchirp-module-test/module.py',
      ],
      hasLib64: true,
      hasBin: true,
      home: '/home/randy',
    );

    expect(args, contains('--unshare-net'));
    expect(args, contains('--die-with-parent'));
    // The launch starts bwrap with includeParentEnvironment: false. Avoid
    // --clearenv because Ubuntu 20.04 still ships bubblewrap 0.4 without it.
    expect(args, isNot(contains('--clearenv')));
    expect(args, contains('--setenv'));
    expect(args.contains('--dev'), isFalse);
    expect(args, contains('/dev/ttyUSB0'));
    expect(args, contains('--dev-bind'));
    for (var index = 0; index < args.length - 1; index++) {
      if (args[index] != '--ro-bind' && args[index] != '--bind') continue;
      expect(args[index + 1], isNot('/home/randy'));
      expect(args[index + 1], isNot('/home'));
      expect(args[index + 1], isNot('/Users'));
    }
  });

  test('linux bubblewrap refuses a port that is not a radio device', () {
    expect(
      () => linuxBubblewrapArguments(
        workDir: '/tmp/newchirp-module-test',
        python: '/usr/bin/python3',
        pythonRoots: ['/usr'],
        chirpSource: '/home/randy/src/chirp',
        driverDir: null,
        readOnlyFiles: const [],
        readWriteFiles: const [],
        serialPort: '/dev/sda',
        pythonArguments: const ['/tmp/bridge.py'],
        hasLib64: false,
        hasBin: true,
        home: '/home/randy',
      ),
      throwsA(isA<ModuleSandboxException>()),
    );
  });

  test(
    'macOS launch plan uses sandbox-exec and a private environment',
    () async {
      if (!Platform.isMacOS) return;
      final source = chirpSourceForTests();
      if (source == null) {
        markTestSkipped('Pinned CHIRP source is not downloaded');
        return;
      }
      final sandbox = ModuleSandbox();
      addTearDown(sandbox.dispose);
      final module = File('${Directory.systemTemp.path}/newchirp-plan-$pid.py');
      await module.writeAsString('print("hi")\n');
      addTearDown(() async {
        if (await module.exists()) await module.delete();
      });

      final launch = await sandbox.prepare(
        python: 'python3',
        chirpSource: Directory(source).absolute.path,
        driverDir: null,
        wheel: module.absolute.path,
        bridge: module.absolute.path,
        modulePath: module.path,
        arguments: [module.absolute.path, '--module', module.path],
      );

      expect(launch.executable, '/usr/bin/sandbox-exec');
      expect(launch.environment['HOME'], launch.workingDirectory);
      expect(launch.environment.containsKey('SSH_AUTH_SOCK'), isFalse);
      expect(
        launch.environment.keys,
        unorderedEquals([
          'HOME',
          'TMPDIR',
          'TEMP',
          'TMP',
          'PYTHONNOUSERSITE',
          'PYTHONDONTWRITEBYTECODE',
          'PATH',
          'LANG',
        ]),
      );
      final profile = File(
        '${launch.workingDirectory}/profile.sb',
      ).readAsStringSync();
      expect(profile, contains('(deny network*)'));
      final moduleFlag = launch.arguments.indexOf('--module');
      expect(moduleFlag, greaterThanOrEqualTo(0));
      expect(launch.arguments[moduleFlag + 1], endsWith('/module.py'));
      expect(launch.arguments[moduleFlag + 1], isNot(module.absolute.path));
    },
  );
}
