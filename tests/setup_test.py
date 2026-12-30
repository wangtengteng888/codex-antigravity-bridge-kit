"""Exercise setup only in a disposable tree. Never register with the user's desktops."""
import json
import os
from contextlib import nullcontext
import subprocess
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError:
        return
    raise AssertionError('Unsafe state was accepted')


def exercise(base):
    root, home, project = (base / s for s in ('core', 'profile', 'test project 测试'))
    home.mkdir()
    project.mkdir()
    files = setup.config_files(home)
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    files['mcp'].write_bytes(b'')
    assert setup.inspect(files, root) == 'unregistered'
    refused(setup.project_path, home, home)
    refused(setup.project_path, Path(home.anchor), home)
    backup = setup.private_backup(base)
    setup.snapshot(files, backup)
    assert json.loads((backup / 'before.json').read_bytes())['policy'] is None
    assert (backup / 'mcp').read_bytes() == b''
    with setup.candidate(root) as staged:
        assert staged != root and not root.exists()
        setup.initial_scope(staged, files['policy'], project)
        assert not files['policy'].exists()
        staged.rename(root)
    setup.install_core(root, backup)
    with setup.candidate(root) as same:
        assert same == root
        setup.install_core(same, backup)
    git_root = base / 'git'
    git_root.mkdir()
    subprocess.run(['git','init','-q',git_root], check=True)
    setup.initial_scope(root, files['policy'], git_root)
    nested = git_root / 'sub'
    nested.mkdir()
    refused(setup.initial_scope,root,files['policy'],nested)
    subprocess.run(['git','-C',git_root,'worktree','add','--orphan','-b','extra',base/'extra'],check=True)
    refused(setup.initial_scope,root,files['policy'],git_root)

    scripts = setup.package(root) / 'scripts'
    plan = """
      import {pathToFileURL} from 'node:url'
      const [script,home,root,policy] = process.argv.slice(2)
      const {planAntigravityInstallation} = await import(pathToFileURL(script))
      const p = planAntigravityInstallation({home, root, codeConfigDir:home, appData:home,
        targets:['codex','desktop'], node:process.execPath, env:{CODEX_BRIDGE_PROJECT_POLICY:policy}})
      console.log(JSON.stringify({codex:p.codex, edits:p.edits.map(e=>[e.file,e.next])}))
    """
    saved = json.loads(setup.command(['node','--input-type=module','-e',plan,'fixture',
                        scripts/'install-antigravity-bridge.mjs',home,setup.package(root),files['policy']]))
    for name, text in saved['edits']:
        assert Path(name) in (files['mcp'],files['settings'],files['sidecar'])
        Path(name).write_text(text, encoding='utf8')
    refused(setup.inspect, files, root)
    assert str(files['policy']) in str(saved['codex']).replace('\\\\','\\')
    src = setup.package(root) / 'src'
    files['codex'].write_text(
        '[mcp_servers.antigravity-bridge]\nargs = ' + json.dumps([str(src/'antigravity-bridge.mjs')]) +
        '\n[mcp_servers.antigravity-bridge.env]\nCODEX_BRIDGE_PROJECT_POLICY = ' + json.dumps(str(files['policy'])) +
        '\n[mcp_servers.codex-native-relay]\nargs = ' + json.dumps([str(src/'native-relay-companion.mjs')]), encoding='utf8')
    files['relay'].write_bytes(b'{"desktopTasks":true}')
    assert setup.inspect(files, root) == 'registered'
    with patch.object(setup, 'command', return_value='{"workspace":{"authorizedBy":"fixture"}}') as run:
        setup.register(root,files,project,True)
        calls = [call.args[0] for call in run.call_args_list]
        assert '--dry-run' in calls[0] and calls[1][-1] == 'create' and project in calls[1]
        assert calls[-1][2:] == ['--setup','--desktop-tasks']
        assert all('--full-access' not in call and 'allow-parent' not in call for call in calls)
    tool = setup.project_tool(root)
    setup.initial_scope(root,files['policy'],project,True)
    setup.authorized(files['policy'],root,project)
    setup.command(['node',tool,'revoke',project,'--file',files['policy']])
    before = files['policy'].read_bytes()
    refused(setup.initial_scope,root,files['policy'],project,True)
    refused(setup.authorized,files['policy'],root,project)
    # Existing revoke + no core must fail before deployment, backup or registration.
    local = base / 'new local'
    local.mkdir()
    env = {'LOCALAPPDATA': str(local), 'SystemRoot': os.environ['SystemRoot'], 'PATH': os.environ['PATH'],
           'PATHEXT': os.environ['PATHEXT']}
    clean = base / 'clean'
    revoked = setup.config_files(clean)['policy']
    revoked.parent.mkdir(parents=True)
    revoked.write_bytes(before)
    with patch.object(setup.Path,'home',return_value=clean), patch.dict(os.environ,env,clear=True), \
         patch.object(setup, 'authorized', wraps=setup.authorized) as check, \
         patch.object(setup,'candidate',return_value=nullcontext(root)), \
         patch.object(setup,'private_backup') as copy, patch.object(setup,'registration_plan') as registration, \
         patch.object(sys,'argv',['setup.py','apply','--register','--project',str(project)]):
        refused(setup.main)
        check.assert_called_once_with(revoked,root,project)
        copy.assert_not_called()
        registration.assert_not_called()
        assert not list(local.iterdir())
    with patch.object(setup, 'command') as run:
        refused(setup.register,root,files,project,True)
        assert run.call_count == 1
    assert before == files['policy'].read_bytes()
    files['relay'].write_bytes(b'{"desktopTasks":false}')
    refused(setup.inspect,files,root)
    tool.write_bytes(b'// local edit')
    refused(setup.project_tool,root)


if __name__ == '__main__':
    setup.verify()
    with tempfile.TemporaryDirectory(prefix='kit-setup-') as folder:
        exercise(Path(folder))
    print('Isolated setup checks passed (live registration not invoked)')
