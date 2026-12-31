"""Windows deployment for the default profile. No desktop messages or UI automation."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
from desktop_check import preflight
from install import HERE, read, require, safe, write_new


def command(args, env=None, cwd=None, timeout=95):
    r = subprocess.run(args, env=env, cwd=cwd, capture_output=True, timeout=timeout)
    require(not r.returncode, f'{Path(args[0]).name} {Path(args[1]).name} failed ({r.returncode}). Check the current step locally.')
    return r.stdout.decode('utf-8-sig', errors='replace')


def verify():
    for line in read(HERE / 'SHA256SUMS').decode().splitlines():
        digest, name = line.split('  ', 1)
        target = HERE / name
        require(not Path(name).drive and not Path(name).root and target.is_relative_to(HERE) and hashlib.sha256(read(target)).hexdigest() == digest,
                'Release verification failed')


def package(root):
    return root / 'node_modules/@minhspark/codex-mcp-bridge'


def project_tool(root):
    path = package(root) / 'scripts/bridge-projects.mjs'
    require(hashlib.sha256(read(path)).hexdigest() == '65ae2f0e3a20e97e13fef9cfc45bc0e5ffb9ee2dbf8993b31b823f178ab3ce84',
            'Unrecognized project helper. Preserve the installation.')
    return path


@contextmanager
def candidate(root):
    if root.exists():
        yield root
        return
    require(shutil.which('npm.cmd'), 'npm required')
    safe(root.parent, True)
    require(not root.exists(), 'Destination exists')
    with tempfile.TemporaryDirectory(dir=root.parent, prefix='bridge-stage-') as tmp:
        staged = Path(tmp) / 'core'
        staged.mkdir()
        for name in ('package.json', 'package-lock.json'):
            write_new(staged / name, read(HERE / 'tests/upstream' / name))
        command([shutil.which('npm.cmd'), 'ci', '--ignore-scripts', '--no-fund', '--no-audit'],
                cwd=staged, timeout=300)
        yield staged


def install_core(root, backup):
    args = ['--install', root]
    for step in ['plan', 'apply', 'check']:
        extra = ['--backup', backup / 'modules'] if step == 'apply' else []
        print(command([sys.executable, '-B', HERE / 'install.py', step, *args, *extra]).strip())


def config_files(home):
    codex = home / '.codex'
    ag = home / '.gemini/config'
    return {'codex': codex / 'config.toml', 'relay': codex / 'native-relay.json',
            'mcp': ag / 'mcp_config.json', 'sidecar': ag / 'sidecars/codex-bridge/sidecar.json',
            'settings': ag / 'config.json', 'policy': home / '.config/GptClaudeBridge/projects.json'}


def inspect(files, root):
    def config(key):
        path = files[key]
        if not path.exists():
            return {}
        text = read(path).decode('utf-8-sig')
        if key == 'codex':
            return tomllib.loads(text)
        return json.loads(text) if text.strip() else {}
    servers = config('codex').get('mcp_servers', {})
    ag = config('mcp').get('mcpServers', {})
    entries = [servers.get('antigravity-bridge'), servers.get('codex-native-relay'),
               ag.get('agent-bridge'), config('sidecar') or None]
    side = config('settings').get('sidecars', {}).get('codex-bridge')
    if not any(e is not None for e in entries) and side is None and not files['relay'].exists():
        return 'unregistered'
    require(all(entries) and side and side.get('enabled') is True, 'Partial or disabled registration. Preserve it and inspect before continuing.')
    src = package(root) / 'src'
    roles = ['antigravity-bridge', 'native-relay-companion','antigravity-outbound-bridge','antigravity-sidecar']
    for i, (entry, role) in enumerate(zip(entries, roles)):
        args = entry.get('args', [])
        script = role + '.mjs'
        direct = bool(args) and Path(args[0]) == src / script
        managed = len(args) >= 2 and Path(args[0]) == src / 'mcp-supervisor.mjs' and args[1] == script
        require((direct or managed) and entry.get('enabled', True) is True, 'Different or disabled entry. Keep existing configuration.')
        if i in (0, 2):
            env = entry.get('env', {})
            require(Path(env.get('CODEX_BRIDGE_PROJECT_POLICY', '')) == files['policy'],
                    'Missing or custom policy binding. Do not replace it.')
    require(config('relay').get('desktopTasks') is True, 'Desktop task creation is not enabled.')
    return 'registered'


def private_backup(root):
    safe(root, True)
    backup = root / ('bridge-backup-' + uuid.uuid4().hex)
    backup.mkdir()
    system = Path(os.environ['SystemRoot']) / 'System32'
    sid = subprocess.check_output([system/'whoami.exe', '/user', '/fo', 'csv', '/nh']).strip().split(b',')[-1].strip(b'"').decode('ascii')
    require(sid.startswith('S-1-'), 'Cannot determine backup owner')
    command([system/'icacls.exe', backup, '/inheritance:r', '/grant:r', '*'+sid+':(OI)(CI)F'])
    return backup


def snapshot(files, backup):
    before = {}
    for key, path in files.items():
        if path.exists():
            data = read(path)
            write_new(backup / key, data)
            before[key] = hashlib.sha256(data).hexdigest()
        else:
            before[key] = None
    write_new(backup / 'before.json', json.dumps(before).encode())


def initial_scope(root, policy, project, create=False):
    module = package(root) / 'src/project-policy.mjs'
    require(hashlib.sha256(read(module)).hexdigest() == '6ef432f36822588b1889b37c0197dd57ce830e94f68ff08c575191f2e59a3ef5',
            'Unrecognized project policy module')
    script = """
      import fs from 'node:fs'
      import {pathToFileURL} from 'node:url'
      const [module,policy,project,mode] = process.argv.slice(1)
      const {scopeEntry,updateProjectPolicy} = await import(pathToFileURL(module))
      function entry() {
        const e = scopeEntry(project, 'project')
        if (e.repository && (e.worktrees.length !== 1 || e.worktrees[0].path !== e.path))
          throw Error('Select a single worktree root')
        return e
      }
      if (mode === 'create') updateProjectPolicy(policy, current => {
        if (fs.existsSync(policy) || current.grants.length || current.denies.length)
          throw Error('Policy changed')
        current.grants.push(entry())
      })
      else entry()
    """
    try:
        command(['node','--input-type=module','-e',script,module,policy,project,
                 'create' if create else 'check'])
    except ValueError:
        raise ValueError('Check Git identity, single worktree root and absence of existing policy') from None


def registration_plan(root, files):
    scripts = package(root) / 'scripts'
    for name, digest in [('install-antigravity-bridge.mjs','3890e0ac4d0fc72d60a988a39306ed7db677c6a9995ddb0ecb829e4180003a4b'),
                         ('install-native-relay.mjs','be1d41afd357d089c5c1485eebb67a3fda82e61307a6fa271a84801ff3e7511c')]:
        require(hashlib.sha256(read(scripts/name)).hexdigest() == digest, 'Unknown registration script')
    env = dict(os.environ, CODEX_BRIDGE_PROJECT_POLICY=str(files['policy']))
    bridge = ['node', scripts/'install-antigravity-bridge.mjs', '--codex', '--desktop']
    print('Checking desktop registration and native Codex executable')
    command([*bridge, '--dry-run'], env)
    return bridge, env


def register(root, files, project, allow):
    scripts = package(root) / 'scripts'
    bridge, env = registration_plan(root, files)
    if allow:
        require(not files['policy'].exists(), 'Existing policy cannot be replaced')
        initial_scope(root, files['policy'], project, create=True)
    authorized(files['policy'], root, project)
    print('Registering desktop bridge and native relay')
    command(bridge, env)
    command(['node', scripts/'install-native-relay.mjs', '--setup', '--desktop-tasks'], env)
    require(inspect(files, root) == 'registered', 'Verify the registered endpoints')


def authorized(policy, root, project):
    result = json.loads(command(['node', project_tool(root),
                                 'check', project, '--file', policy]))
    require((result.get('workspace') or {}).get('authorizedBy'), 'Project not authorized')


def project_path(project, home):
    require(project.is_absolute() and project.drive and not project.drive.startswith('\\'),
            'Use an absolute local project directory')
    safe(project, True)
    require(project != home and project not in home.parents and project != Path(project.anchor),
            'Use a dedicated project, never a home or drive root')
    for base in (home/'.codex', home/'.gemini', home/'.config', home/'AppData',
                 *(Path(os.environ[key]) for key in ('SystemRoot','ProgramFiles','ProgramFiles(x86)','ProgramData')
                   if os.environ.get(key))):
        require(not project.is_relative_to(base), 'Use a project outside system and settings directories')
    return project

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action', choices=['plan','apply'])
    cli.add_argument('--project', type=Path, required=True)
    cli.add_argument('--register', action='store_true', help='Permit registration of previously absent desktop services')
    cli.add_argument('--allow-project', action='store_true', help='Create the first grant for this exact project only')
    args = cli.parse_args()
    require(sys.platform == 'win32', 'Windows required')
    verify()
    home = Path.home()
    local = Path(os.environ['LOCALAPPDATA'])
    root = local / 'codex-mcp-bridge'
    project = project_path(args.project, home)
    files = config_files(home)
    require(Path(os.getenv('CODEX_HOME', home/'.codex')) == home/'.codex', 'Custom CODEX_HOME requires separate review')
    require(Path(os.getenv('CODEX_BRIDGE_PROJECT_POLICY',files['policy'])) == files['policy'], 'Custom project policy detected')
    require(not any(os.getenv(k) for k in ('CODEX_NATIVE_RELAY_NAME','CODEX_BRIDGE_HARDENED','CODEX_BRIDGE_ALLOWED_ROOTS')),
            'Custom bridge settings detected. Preserve them and inspect the installation.')
    state = inspect(files, root)
    fresh = not root.exists()
    print('installation:', 'absent' if fresh else 'present', 'registration:', state,
          'policy:', 'present' if files['policy'].exists() else 'absent')
    require(shutil.which('node'), 'Node.js required')
    require(not fresh or state == 'unregistered', 'Registration exists without matching files')
    policy = files['policy']
    missing = not policy.exists()
    require(not missing or state == 'unregistered', 'Registered installation is missing its policy')
    require(not args.allow_project or (state == 'unregistered' and args.register and missing),
            'Initial grant requires --register and no existing policy')
    if args.action == 'apply':
        require(state == 'registered' or args.register, 'First registration needs explicit --register')
        require(not missing or args.allow_project, 'Missing policy. Do not implicitly grant access.')
    with candidate(root) as source:
        require(fresh == (source != root), 'Installation changed during inspection')
        plan = json.loads(command([sys.executable, '-B', HERE/'install.py', 'plan', '--install', source]))
        print(json.dumps(plan))
        if missing:
            initial_scope(source, policy, project)
            print('No policy. First grant would require --register --allow-project.')
        else:
            authorized(policy, source, project)
            print('Project is authorized')
        project_file = preflight(home, project, package(source)/'src')
        if state == 'unregistered':
            registration_plan(source, files)
        if args.action == 'plan':
            return
        if state == 'registered' and not plan['changed']:
            print('Already current on disk. Check live desktop readiness separately.')
            return
        require(preflight(home, project, package(source)/'src') == project_file,
                'Desktop project changed during planning')
        backup = private_backup(local)
        print('Backup:', backup, flush=True)
        if state == 'unregistered':
            snapshot(files, backup)
        if fresh:
            require(not root.exists(), 'Concurrent installation')
            source.rename(root)
    install_core(root, backup)
    if state == 'unregistered':
        try:
            require(inspect(files, root) == state, 'Registration changed during installation')
            register(root, files, project, args.allow_project)
        except Exception:
            print('Registration incomplete. Preserve the backup and review before.json and README.zh-CN.md before retrying.',
                  file=sys.stderr)
            raise
    authorized(files['policy'], root, project)
    print('Core and registration verified. Run runtime.mjs --wait-sec=30, then check native status.')
    print('If NOT_RUNNING persists, let both desktops finish work and reopen normally. Do not re-register.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, AttributeError, TypeError, KeyError, OSError, subprocess.SubprocessError) as error:
        print(str(error) if type(error) is ValueError else type(error).__name__, file=sys.stderr)
        sys.exit(2)
