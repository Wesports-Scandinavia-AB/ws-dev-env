"""Preview/apply the shared layer from another bootstrap, without taking over auth."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
COMMANDS = {'vscode': 'code', 'claude-code': 'claude', 'windows-terminal': 'wt'}
APPS = {'vscode': 'Visual Studio Code.app', 'claude-desktop': 'Claude.app',
        'ghostty': 'Ghostty.app', 'herdr-app': 'Herdr.app'}


def checked(command, allowed=()):
    result = subprocess.run(command, encoding='utf-8', errors='replace', capture_output=True)
    if result.returncode and (result.returncode & 0xFFFFFFFF) not in allowed:
        raise RuntimeError(f'{Path(str(command[0])).name} failed ({result.returncode}); shared setup stopped')
    return result


def refresh_path():
    if sys.platform == 'win32':
        import winreg
        paths = []
        for hive, key in [(winreg.HKEY_LOCAL_MACHINE, r'SYSTEM\CurrentControlSet\Control\Session Manager\Environment'),
                          (winreg.HKEY_CURRENT_USER, 'Environment')]:
            with winreg.OpenKey(hive, key) as handle:
                try:
                    paths.append(os.path.expandvars(winreg.QueryValueEx(handle, 'Path')[0]))
                except FileNotFoundError:
                    pass
        os.environ['PATH'] = os.pathsep.join(paths + [os.environ.get('PATH', '')])


class Native:
    def __init__(self, system, home):
        self.system, self.home = system, home

    def run(self, command, allowed=()):
        return checked(command, allowed)

    def installed(self, item):
        command = COMMANDS.get(item['name'], item['name'])
        if item['name'] == 'python' and self.system == 'Darwin':
            command = 'python3.12'
        if shutil.which(command):
            return True
        if self.system == 'Darwin':
            app = APPS.get(item['name'])
            if app and any((base / app).exists() for base in [Path('/Applications'), self.home / 'Applications']):
                return True
            if item.get('brew'):
                return self.run(['brew', 'list', '--versions', '--cask' if item.get('cask') else '--formula', item['brew']], (1,)).returncode == 0
        elif item.get('winget'):
            return self.run(['winget', 'list', '--id', item['winget'], '--exact', '--accept-source-agreements', '--disable-interactivity'], (0x8A150014,)).returncode == 0
        if self.system == 'Windows' and item['name'] == 'herdr-app':
            return (Path(os.environ['LOCALAPPDATA']) / 'Programs/herdr-app/herdr-app.exe').is_file()
        return False

    def refresh(self):
        refresh_path()
        if self.system == 'Windows' and shutil.which('npm.cmd'):
            prefix = Path(self.run(['npm.cmd', 'prefix', '--global']).stdout.strip())
            if prefix.is_dir():
                persist_path(self.home, self.system, prefix)
                refresh_path()


def install_packages(items, system, native):
    npm = 'npm.cmd' if system == 'Windows' else 'npm'
    for item in items:
        supported = item.get('npm') or item.get('winget' if system == 'Windows' else 'brew') or (system == 'Windows' and item.get('windows_script'))
        if not supported or native.installed(item):
            continue
        if item.get('npm'):
            command = [npm, 'install', '--global', item['npm']]
        elif system == 'Windows' and item.get('windows_script'):
            command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(ROOT / item['windows_script'])]
        elif system == 'Windows':
            command = ['winget', 'install', '--id', item['winget'], '--exact', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity']
        else:
            command = ['brew', 'install', '--cask' if item.get('cask') else '--formula', item['brew']]
        print('Install shared tool: ' + item['name'])
        native.run(command)
        native.refresh()
        if not native.installed(item):
            raise RuntimeError('Shared package installation readback failed: ' + item['name'])
    if not shutil.which('pnpm'):
        native.run([npm, 'install', '--global', 'pnpm@9'])
        native.refresh()


def protect_path(path, home):
    if not path.is_relative_to(home):
        raise ValueError('Managed path must remain inside the selected home')
    for item in [path, *path.parents]:
        if item == home:
            break
        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
            raise ValueError('Refusing linked managed path')


def persist_path(home, system, scripts):
    if system == 'Windows':
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Environment', 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as key:
            try:
                previous, kind = winreg.QueryValueEx(key, 'Path')
            except FileNotFoundError:
                previous, kind = '', winreg.REG_EXPAND_SZ
            if str(scripts).casefold() not in [p.casefold() for p in previous.split(';')]:
                winreg.SetValueEx(key, 'Path', 0, kind, previous + (';' if previous else '') + str(scripts))
    else:
        profile = home / '.zprofile'
        protect_path(profile, home)
        content = profile.read_text(encoding='utf-8') if profile.exists() else ''
        line = 'export PATH=' + shlex.quote(str(scripts)) + ':"$PATH"'
        if line not in content.splitlines():
            if profile.exists():
                backup = profile.with_name('.zprofile.ws-dev-env.bak')
                if not backup.exists():
                    with backup.open('x', encoding='utf-8') as stream:
                        stream.write(content)
            profile.write_text(content + ('\n' if content and not content.endswith('\n') else '') + line + '\n', encoding='utf-8')


def wsg_python(home, system):
    if checked([sys.executable, '-m', 'wsg', '--version'], (1,)).returncode == 0:
        return sys.executable
    root = home / '.local/share/ws-dev-env/wsg-venv'
    protect_path(root, home)
    if root.exists() and not (root / 'pyvenv.cfg').is_file():
        raise ValueError('Existing wsg environment path is not a virtual environment')
    if not root.exists():
        checked([sys.executable, '-m', 'venv', str(root)])
    scripts = root / ('Scripts' if system == 'Windows' else 'bin')
    python = scripts / ('python.exe' if system == 'Windows' else 'python')
    if checked([str(python), '-m', 'wsg', '--version'], (1,)).returncode:
        checked([str(python), '-m', 'pip', 'install', 'git+ssh://git@github.com/Wesports-Scandinavia-AB/wsg-cli.git'])
        checked([str(python), '-m', 'wsg', '--version'])
    persist_path(home, system, scripts)
    os.environ['PATH'] = str(scripts) + os.pathsep + os.environ.get('PATH', '')
    return str(python)


def setup(home, system, apply=False, root=None, native=None):
    if system not in ['Windows', 'Darwin']:
        raise ValueError('Shared integration supports Windows and macOS only')
    saved = home / '.ws-dev-env.json'
    config = json.loads(saved.read_text(encoding='utf-8-sig')) if saved.exists() else {}
    destination = Path(root or config.get('root') or home / 'source/repos').expanduser()
    if not destination.is_absolute():
        raise ValueError('Repository root must be absolute')
    items = json.loads((ROOT / 'packages.json').read_text(encoding='utf-8'))['packages']
    print('Shared ws-dev-env layer: packages, pnpm, wsg, declared repositories, shared instructions and skills.')
    print(f'Repository root: {destination}. Saved personal layer is ignored; saved configuration is unchanged.')
    print('Existing commands/apps are reused. Authentication and SSH keys must already be ready.')
    if not apply:
        return 0
    if os.environ.get('CLAUDE_CONFIG_DIR') or os.environ.get('CODEX_HOME'):
        raise ValueError('Custom agent homes require a reviewed layout before shared integration')
    native = native or Native(system, home)
    native.run(['gh', 'auth', 'status'])
    # Never open authentication dialogs or change Git credential helpers.
    os.environ['GIT_TERMINAL_PROMPT'] = '0'
    os.environ.setdefault('GIT_SSH_COMMAND', 'ssh -o BatchMode=yes')
    install_packages(items, system, native)
    destination.mkdir(parents=True, exist_ok=True)
    for raw in (ROOT / 'repos.txt').read_text(encoding='utf-8').splitlines():
        repo = raw.strip()
        if not repo or repo.startswith('#') or repo == 'Wesports-Scandinavia-AB/ws-dev-env':
            continue
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo):
            raise ValueError('Invalid shared repository name')
        target = destination / repo.split('/')[1]
        if target.exists():
            origin = native.run(['git', '-C', str(target), 'remote', 'get-url', 'origin']).stdout.strip()
            if origin.removesuffix('.git') not in ['git@github.com:' + repo, 'https://github.com/' + repo]:
                raise ValueError('Existing shared repository has a different origin; preserving it')
        else:
            native.run(['git', 'clone', 'git@github.com:' + repo + '.git', str(target)])
    native.run([sys.executable, str(ROOT / 'sync-instructions.py')])
    python = wsg_python(home, system)
    native.run([python, str(ROOT / 'sync-skills.py'), '--with-wsg', '--layer', str(ROOT)])
    print('Shared integration completed; personal configuration can now be applied.')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['plan', 'apply'], nargs='?', default='plan')
    parser.add_argument('--root', type=Path)
    args = parser.parse_args()
    try:
        return setup(Path.home().resolve(), platform.system(), args.command == 'apply', args.root)
    except (OSError, ValueError, RuntimeError) as error:
        print(f'Shared integration failed: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
