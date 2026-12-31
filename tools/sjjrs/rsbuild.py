"""Finding dotnet and (re)building the RsBuild console program (tools/RsBuild), shared by make_all.py and build_dlc.py."""
import shutil
import subprocess
from pathlib import Path

PROJ = Path(__file__).resolve().parent.parent / 'RsBuild'
DLL = PROJ / 'bin' / 'Release' / 'net10.0' / 'RsBuild.dll'
# added to the restore, so the build also works where the user's NuGet configuration has no source at all (the PowerShell
# NuGet provider leaves an empty one on a fresh Windows)
NUGET_SOURCE = '-p:RestoreAdditionalProjectSources=https://api.nuget.org/v3/index.json'
DOTNET_CANDIDATES = (r'C:\Program Files\dotnet\dotnet.exe', '/usr/share/dotnet/dotnet',
                     '/usr/local/share/dotnet/dotnet')


def find_dotnet():
    """Path of the dotnet executable (PATH first, then the usual install places), or None."""
    exe = shutil.which('dotnet')
    if exe:
        return exe
    for c in DOTNET_CANDIDATES:
        if Path(c).exists():
            return c
    return None


def stale(clone=None):
    """True when the built RsBuild.dll is missing or older than its source or than the Rocksmith2014.NET checkout."""
    if not DLL.exists():
        return True
    built = DLL.stat().st_mtime
    inputs = [PROJ / 'Program.fs', PROJ / 'RsBuild.fsproj']
    if clone is not None and (Path(clone) / '.git').exists():
        inputs += [Path(clone) / '.git' / n for n in ('HEAD', 'FETCH_HEAD', 'ORIG_HEAD')]
    return any(p.exists() and p.stat().st_mtime > built for p in inputs)


def ensure(dotnet, env, clone=None):
    """Builds RsBuild when it is stale; returns the return code of the build (0 when nothing had to be done)."""
    if not stale(clone):
        return 0
    return subprocess.run([dotnet, 'build', '-c', 'Release', NUGET_SOURCE, str(PROJ)], env=env).returncode
