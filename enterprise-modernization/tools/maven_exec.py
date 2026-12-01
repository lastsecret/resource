"""Shared Maven launch policy. Normal Maven settings/mirrors are respected.
Windows batch launch uses explicit cmd.exe with restricted, quoted arguments.
This is a trusted-build launcher, not a sandbox.
"""
import os
import re
import shutil
from pathlib import Path

MODES = ('online', 'offline')


def mode_args(mode):
    if mode not in MODES:
        raise ValueError('Invalid Maven mode: choose online or offline')
    return ['-o'] if mode == 'offline' else []


def find_maven():
    # On Windows prefer the official distribution's launcher (mvn.cmd).
    names = ('mvn.cmd', 'mvn.exe', 'mvn.bat') if os.name == 'nt' else ('mvn',)
    return next((p for name in names if (p := shutil.which(name))), None)


def launch(command, windows=None, system_root=None):
    """Return a subprocess argument vector or explicit Windows command line.

    cmd's parsing differs from CreateProcess/CRT quoting. Do not use shell=True
    or interpolate unrestricted strings into a batch command. Ordinary paths
    with spaces and parentheses work; reject shell metacharacters conservatively.
    """
    args = [str(x) for x in command]
    if not args or any(not a or '\x00' in a for a in args):
        raise ValueError('Invalid Maven command argument')
    if windows is None:
        windows = os.name == 'nt'
    if not windows or not args[0].lower().endswith(('.cmd', '.bat')):
        return args
    root = system_root or os.environ.get('SystemRoot')
    if not root:
        raise ValueError('Windows SystemRoot unavailable')
    # Percent expansion occurs even inside quotes. Reject ! as launchers may
    # enable delayed expansion; use Maven -P-profile instead of -P!profile.
    if any(re.search(r'[\x00-\x1f"%&|<>^!]', a) for a in [*args, root]):
        raise ValueError('Unsupported Windows batch argument; use paths/profile arguments without shell metacharacters')
    from pathlib import PureWindowsPath
    cmd = str(PureWindowsPath(root) / 'System32' / 'cmd.exe')
    if not PureWindowsPath(cmd).is_absolute():
        raise ValueError('Invalid Windows SystemRoot')
    # /s strips the outer quote pair, leaving each argument individually quoted.
    # Pass a raw command line rather than subprocess.list2cmdline (CRT rules).
    return '"' + cmd + '" /d /v:off /s /c "' + ' '.join('"' + a + '"' for a in args) + '"'


def java_executable(home):
    return Path(home) / 'bin' / ('java.exe' if os.name == 'nt' else 'java')
