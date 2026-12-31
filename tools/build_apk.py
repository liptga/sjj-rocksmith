"""Builds the Android tap-marker app (android/) into data/V<version>/apk/sjj_tap_marker_V<version>.apk.

Runs the Gradle wrapper of android/ (`gradlew assembleDebug`, the program version passed as the app's versionName)
and copies the debug APK into the generated folder of the current program version. A version is built only once:
when its APK already exists nothing is run (--force rebuilds it). Needs a Java 17-21 JDK (JAVA_HOME) and an Android
SDK with platform 36 and build-tools 36 (ANDROID_HOME); the GUI's "Build Android app" button passes both. The first
build downloads Gradle and the Android Gradle plugin (internet needed, several minutes).

    python tools/build_apk.py            # build the APK of the current version unless it exists
    python tools/build_apk.py --force    # rebuild it
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sjjrs import config  # noqa: E402

ANDROID = config.ROOT / 'android'
BUILT_APK = Path('app', 'build', 'outputs', 'apk', 'debug', 'app-debug.apk')    # relative to ANDROID
ENV_VARS = ('JAVA_HOME', 'ANDROID_HOME')


def apk_path(cfg):
    """Where the APK of the current program version is kept (only the file name carries the version)."""
    return config.gen_dir(cfg) / 'apk' / f'sjj_tap_marker_V{config.version()}.apk'


def gradlew():
    return ANDROID / ('gradlew.bat' if os.name == 'nt' else 'gradlew')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--force', action='store_true', help='rebuild even if the APK of this version exists')
    a = ap.parse_args(argv)
    out = apk_path(config.load())
    if out.exists() and not a.force:
        print(f'already built: {out}')
        return 0
    missing = [v for v in ENV_VARS if not os.environ.get(v)]
    if missing:
        sys.exit(f'{" and ".join(missing)} not set: install a Java 17-21 JDK and the Android SDK 36 '
                 f'(the window\'s Requirements box shows how) or set the variable(s) yourself')
    built = ANDROID / BUILT_APK
    built.unlink(missing_ok=True)                  # an APK of an earlier build must not pass for this one
    cmd = [str(gradlew()), '--no-daemon', 'assembleDebug', f'-PsjjVersion={config.version()}']
    print('running: ' + ' '.join(cmd), flush=True)
    try:
        rc = subprocess.run(cmd, cwd=ANDROID).returncode
    except OSError as e:
        sys.exit(f'cannot run the Gradle wrapper: {e}')
    if rc:
        sys.exit(f'the Gradle build failed (exit code {rc}), see its messages above')
    if not built.exists():
        sys.exit(f'the Gradle build left no APK at {built}')
    out.parent.mkdir(parents=True, exist_ok=True)
    part = out.with_name(out.name + '.part')
    shutil.copyfile(built, part)
    os.replace(part, out)
    print(f'built: {out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
