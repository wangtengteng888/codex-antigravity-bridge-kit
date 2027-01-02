"""Exercise the real setup CLI parser and Windows writes in a disposable profile."""
from contextlib import ExitStack, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest
import uuid
from unittest.mock import patch

from windows_env import isolated_env

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import recovery
import shutil
from recovery import guard as full_guard
UPSTREAM = os.environ.get('UPSTREAM_SRC')
import repair_codex as rc
import setup


class LocationReport(unittest.TestCase):
    def capture(self, path):
        out = StringIO()
        with redirect_stdout(out):
            setup.report_location('Backup', path)
        return out.getvalue().splitlines()

    def test_regular_path_keeps_original_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp).resolve(strict=True)
            self.assertEqual(self.capture(path), [f'Backup: {path}'])

    def test_redirected_backup_does_not_replace_undo_path(self):
        logical = Path('Local')/'bridge-backup-test'
        physical = Path('LocalCache')/'Local'/logical.name
        with patch.object(Path, 'resolve', return_value=physical) as resolve:
            lines = self.capture(logical)
        resolve.assert_called_once_with(strict=True)
        self.assertEqual(lines[0], f'Backup: {logical}')
        self.assertIn(str(physical), lines[1])
        self.assertIn('same Python', lines[2])

    def test_unavailable_physical_path_keeps_cli_path(self):
        path = Path('backup')
        for error in (OSError(), RuntimeError()):
            with self.subTest(error=type(error)), patch.object(Path, 'resolve', side_effect=error):
                lines = self.capture(path)
                self.assertEqual(lines[0], f'Backup: {path}')
                self.assertIn('unavailable', lines[1])


class Principal(unittest.TestCase):
    def test_identity_is_bound_to_sid_and_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            src=Path(tmp)
            module=src/'codex-account-context.mjs'
            def context(account):
                module.write_text("export const readCodexAccountContext=()=>("+
                                  json.dumps(dict(status='verified',fingerprint=account))+")",encoding='utf8')
            context('first')
            with patch.object(recovery.subprocess,'check_output',return_value=b'"test","S-1-5-1"') as sid:
                initial=recovery.principal(src,'fixture')
                self.assertEqual(initial,recovery.principal(src,'fixture'))
                context('second')
                self.assertNotEqual(initial,recovery.principal(src,'fixture'))
                context('first')
                sid.return_value=b'"test","S-1-5-2"'
                self.assertNotEqual(initial,recovery.principal(src,'fixture'))
                module.write_text("export const readCodexAccountContext=()=>({status:'unavailable'})")
                with self.assertRaisesRegex(ValueError,'ACCOUNT_UNVERIFIED'):
                    recovery.principal(src,'fixture')


class Recovery(unittest.TestCase):
    def setUp(self):
        scope = ExitStack()
        self.addCleanup(scope.close)
        base = Path(scope.enter_context(tempfile.TemporaryDirectory()))
        self.project = base/'项目'
        self.project.mkdir()
        self.home, self.local = base/'home',base/'app'
        self.root = self.local/'codex-mcp-bridge'
        self.files = setup.config_files(self.home)
        for file in self.files.values():
            file.parent.mkdir(parents=True,exist_ok=True)
        src = setup.package(self.root)/'src'
        src.mkdir(parents=True)
        (src/'mcp-supervisor.mjs').write_bytes(b'fixture')
        node = self.root/'node.exe'
        node.write_bytes(b'fixture')
        def entry(role,env):
            return dict(command=str(node),args=[str(src/'mcp-supervisor.mjs'),role+'.mjs'],env=env)
        common = {recovery.POLICY:str(self.files['policy'])}
        self.items = {rc.SERVERS[0]:entry('antigravity-bridge',dict(common,ANTIGRAVITY_BRIDGE_CALLER='codex')),
                      rc.SERVERS[1]:dict(entry('native-relay-companion',common),env_vars=[recovery.PIPE])}
        docs = dict(settings={'sidecars':{'codex-bridge':{'enabled':True}}},
                    sidecar=entry('antigravity-sidecar',{}),
                    mcp={'mcpServers':{'agent-bridge':entry('antigravity-outbound-bridge',common)}},
                    relay=dict(desktopTasks=True,relayThreadId=str(uuid.uuid4())),
                    policy=dict(grants=[],denies=[]))
        for key,value in docs.items():
            self.files[key].write_text(json.dumps(value),encoding='utf8')
        self.path = self.files['codex']
        self.before = ('\ufeff# 保留这一行\r\nmodel_provider = "alternate"\r\n'
                       '[model_providers.alternate]\r\nname="Example"\r\n'
                       '[mcp_servers.other]\r\ncommand="unrelated"\r\n'
                       '[mcp_servers.other.tools.read]\r\napproval_mode="ask"').encode()
        healthy = rc.render(b'model_provider="original"\n',self.items)
        self.path.write_bytes(healthy+b'[mcp_servers.antigravity-bridge.tools.send]\napproval_mode="approve"\n')
        scope.enter_context(patch.object(Path,'home',return_value=self.home))
        scope.enter_context(patch.dict(os.environ, isolated_env(self.local), clear=True))
        self.identity=scope.enter_context(patch.object(recovery,'principal',return_value='user-a'))
        self.guard=scope.enter_context(patch.object(recovery,'guard',return_value=['stable']))
        self.invoke('remember')
        self.path.write_bytes(self.before)
        self.original = {k:p.read_bytes() for k,p in self.files.items() if k!='codex'}

    def invoke(self,*args):
        with patch.object(sys,'argv',['setup.py',*args,'--project',str(self.project)]):
            setup.main()

    def apply(self,*flags):
        self.invoke('apply','--repair-codex',*flags)

    def test_relay_retarget_after_upgrade(self):
        import relay_runtime
        base=self.local/'OpenAI/Codex/runtimes/cua_node'
        old,new=[base/(ch*16)/'bin/node.exe' for ch in 'ab']
        for f in (old,new):
            f.parent.mkdir(parents=True)
            f.write_bytes(b'fixture')
        self.items[rc.SERVERS[1]]['command']=str(old)
        original=rc.render(self.before,self.items)+b'[mcp_servers.antigravity-bridge.tools.send]\r\napproval_mode="approve"\r\n'
        self.path.write_bytes(original)
        self.invoke('refresh')
        self.invoke('plan','--repair-runtime')
        old.unlink()
        with self.assertRaisesRegex(ValueError,'RELAY_RUNTIME_MISSING'):
            self.invoke('diagnose')
        with self.assertRaisesRegex(ValueError,'CURRENT_CODEX_NODE_REQUIRED'):
            self.invoke('apply','--repair-runtime')
        with patch.object(relay_runtime,'candidate',return_value=(new,'signature')):
            self.invoke('plan','--repair-runtime')
            self.assertEqual(self.path.read_bytes(),original)
            self.identity.return_value='user-b'
            with self.assertRaisesRegex(ValueError,'PROFILE_CHANGED'):
                self.invoke('apply','--repair-runtime')
            self.identity.return_value='user-a'
            self.invoke('apply','--repair-runtime')
            expected=original.replace(rc._toml_str(str(old)).encode(),rc._toml_str(str(new)).encode())
            self.assertEqual(self.path.read_bytes(),expected)
            self.invoke('apply','--repair-runtime')
            self.assertEqual(self.path.read_bytes(),expected)
            backup = next(self.local.glob('bridge-backup-*/runtime.json')).parent
            self.path.write_bytes(expected+b'# changed\n')
            with self.assertRaisesRegex(ValueError,'UNDO_CONFLICT'):
                self.invoke('undo-runtime','--backup',str(backup))
            self.path.write_bytes(expected)
            self.invoke('undo-runtime','--backup',str(backup))
            self.assertEqual(self.path.read_bytes(),original)
            self.invoke('apply','--repair-runtime')
            self.invoke('refresh')
            self.invoke('diagnose')
        self.assertFalse(relay_runtime.managed(self.root/'node.exe',self.local))
        with self.assertRaisesRegex(ValueError,'CUSTOM_RELAY_FORMAT'):
            relay_runtime.retarget(original.replace(b'command = ',b'# custom\ncommand = '),new)

    def test_plan_repair_and_undo(self):
        with self.assertRaisesRegex(ValueError,'CODEX_PAIR_MISSING'):
            self.invoke('diagnose')
        with self.assertRaisesRegex(ValueError,'Partial'):
            self.invoke('apply')
        self.invoke('plan','--repair-codex')
        self.assertEqual(self.path.read_bytes(),self.before)
        self.apply()
        backup, = self.local.glob('bridge-backup-*')
        after=self.path.read_bytes()
        self.assertTrue(after.startswith(self.before))
        data=tomllib.loads(after.decode('utf-8-sig'))
        self.assertEqual(data['model_provider'],'alternate')
        for name in rc.SERVERS:
            self.assertEqual(data['mcp_servers'][name],self.items[name])
        self.assertNotIn(b'approve',after)
        self.apply()
        self.assertEqual(self.path.read_bytes(),after)
        self.invoke('undo-repair','--backup',str(backup))
        self.assertEqual(self.path.read_bytes(),self.before)
        for key,raw in self.original.items():
            self.assertEqual(self.files[key].read_bytes(),raw)

    def test_no_unknown_restore(self):
        (self.local/'bridge-kit-recovery-v1/registration.json').unlink()
        with self.assertRaisesRegex(ValueError,'NO_VERIFIED_BASELINE'):
            self.apply()

    def test_user_changed(self):
        self.identity.return_value='user-b'
        with self.assertRaisesRegex(ValueError,'IDENTITY_OR_INSTALLATION_CHANGED'):
            self.apply()
        self.assertEqual(self.path.read_bytes(),self.before)

    def test_different_home(self):
        with patch.dict(os.environ,{'CODEX_HOME':str(self.home/'other')}):
            with self.assertRaisesRegex(ValueError,'Custom CODEX_HOME'):
                self.apply()

    def test_disabled_partial_and_invalid(self):
        for value in (b'',b'[invalid',b'mcp_servers=1',b'[mcp_servers.antigravity-bridge]',
                      b'[mcp_servers.codex-native-relay]\nenabled=false',
                      b'[mcp_servers.antigravity-bridge]\ndisabled_reason="owner"'):
            self.path.write_bytes(value)
            with self.assertRaises(ValueError):
                self.apply()
            self.assertEqual(self.path.read_bytes(),value)

    def test_block_repair_reports_new_and_existing_directory(self):
        store = self.local/'bridge-kit-recovery-v1'
        # Only the disposable profile created by setUp is touched here.
        store.rename(self.local/'saved-baseline')
        healthy = rc.render(self.before, self.items)
        self.path.write_bytes(healthy)
        for _ in range(2):
            with redirect_stdout(StringIO()) as out:
                self.invoke('block-repair')
            self.assertIn(f'Recovery directory: {store}', out.getvalue())
            self.assertIn('REPAIR_BLOCKED: no services were removed.', out.getvalue())
            self.assertTrue((store/'uninstalled').is_file())
            self.assertEqual(self.path.read_bytes(), healthy)

    def test_isolated_env_derives_missing_drive(self):
        with patch.dict(os.environ, {'SystemRoot': r'X:\Windows', 'PATH': '', 'PATHEXT': ''}, clear=True):
            self.assertEqual(isolated_env(self.local)['SystemDrive'], 'X:')

    def test_uninstalled(self):
        self.invoke('block-repair')
        with self.assertRaisesRegex(ValueError,'REPAIR_BLOCKED'):
            self.apply()

    def test_concurrent_provider_change(self):
        changed=self.before+b'\n# concurrent edit'
        def check(*args):
            if self.guard.call_count==2:
                self.path.write_bytes(changed)
            return ['stable']
        self.guard.side_effect=check
        with self.assertRaisesRegex(ValueError,'CONFIG_CHANGED'):
            self.apply()
        self.assertEqual(self.path.read_bytes(),changed)

    def test_stale_undo(self):
        self.apply()
        backup,=self.local.glob('bridge-backup-*')
        changed=self.path.read_bytes()+b'# new edit'
        self.path.write_bytes(changed)
        with self.assertRaisesRegex(ValueError,'UNDO_CONFLICT'):
            self.invoke('undo-repair','--backup',str(backup))
        self.assertEqual(self.path.read_bytes(),changed)

    def test_no_privilege_copy(self):
        for key in ('tools','approval_mode','bearer_token_env_var'):
            items={k:dict(v) for k,v in self.items.items()}
            items[rc.SERVERS[0]][key]='approve'
            with self.assertRaisesRegex(ValueError,'INVALID_ENTRY'):
                rc.render(self.before,items)

    def test_pending_requests(self):
        folder=self.home/'.codex/antigravity-bridge/desktop-deliveries'
        folder.mkdir(parents=True)
        file=folder/(str(uuid.uuid4())+'.json')
        file.write_text('{"status":"pending"}')
        with self.assertRaisesRegex(ValueError,'DELIVERY_UNRESOLVED'):
            self.apply('--confirm-idle')
        file.write_text('{"status":"accepted","finishedAt":"earlier"}')
        with self.assertRaisesRegex(ValueError,'VERIFY_IDLE'):
            self.apply()
        self.apply('--confirm-idle')

    def test_changed_identity_blocks_refresh(self):
        self.path.write_bytes(rc.render(self.before,self.items))
        self.identity.return_value='user-b'
        with self.assertRaisesRegex(ValueError,'PROFILE_CHANGED'):
            self.invoke('refresh')

    def test_refresh_after_verified_runtime_change(self):
        self.path.write_bytes(rc.render(self.before,self.items))
        (self.root/'node.exe').write_bytes(b'updated')
        with self.assertRaisesRegex(ValueError,'IDENTITY_OR_INSTALLATION_CHANGED'):
            self.invoke('diagnose')
        self.invoke('refresh')
        self.invoke('diagnose')

    def test_encrypted_generations_and_repair(self):
        store = self.local/'bridge-kit-recovery-v1'
        anchor = store/'registration.json'
        original = anchor.read_bytes()
        self.path.write_bytes(rc.render(self.before,self.items))
        with patch.object(recovery,'encrypted_file',return_value=True), \
                patch.object(recovery,'replace_config',side_effect=AssertionError("unexpected rename")):
            for index in (1,2):
                (self.root/'node.exe').write_bytes(bytes([index]))
                self.invoke('refresh')
                self.invoke('refresh')
                self.invoke('diagnose')
                self.assertEqual(recovery.current_baseline(store).name,f'registration-{index:08d}.json')
                self.assertEqual(anchor.read_bytes(),original)
        self.path.write_bytes(self.before)
        self.apply()
        self.invoke('diagnose')
        latest = recovery.current_baseline(store)
        value = latest.read_bytes()
        latest.write_bytes(value[:12])
        with self.assertRaises(ValueError):
            self.invoke('diagnose')
        latest.write_bytes(value.replace(b'"binding": "',b'"binding": "0'))
        with self.assertRaisesRegex(ValueError,'BASELINE_GENERATION_INVALID'):
            self.invoke('diagnose')
        latest.write_bytes(value)
        (store/'registration-00000001.json').unlink()
        with self.assertRaisesRegex(ValueError,'BASELINE_SEQUENCE_INVALID'):
            self.invoke('diagnose')

    def test_encrypted_baseline_requires_encrypted_directory(self):
        self.path.write_bytes(rc.render(self.before,self.items))
        (self.root/'node.exe').write_bytes(b'new')
        with patch.object(recovery,'encrypted_file',side_effect=lambda p:p.is_file()):
            with self.assertRaisesRegex(ValueError,'BASELINE_DIRECTORY_ENCRYPTION_REQUIRED'):
                self.invoke('refresh')

    def test_isolated_python_keeps_system_drive(self):
        import subprocess
        # Store Python may create a literal %SystemDrive% folder in its cwd.
        with tempfile.TemporaryDirectory() as tmp:
            child = subprocess.run([sys.executable, '-B', '-c',
                                    'import os; print(os.getenv("SystemDrive", ""))'],
                                   cwd=tmp, capture_output=True, text=True, check=True, timeout=20)
            self.assertFalse((Path(tmp)/'%SystemDrive%').exists())
            self.assertEqual(child.stdout.strip().lower(), Path(os.environ['SystemRoot']).drive.lower())

    def test_private_backup_inherits_owner_only(self):
        import subprocess
        self.apply()
        backup, = self.local.glob('bridge-backup-*')
        system = Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        check = """
          $ErrorActionPreference = 'Stop'
          $user = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
          foreach ($path in @($env:CHECK_PATH, (Join-Path $env:CHECK_PATH 'config.before'))) {
            $acl = Get-Acl -LiteralPath $path
            if ($acl.Access.Count -ne 1) { exit 2 }
            if ($acl.Access[0].IdentityReference.Translate([System.Security.Principal.SecurityIdentifier]).Value -ne $user) { exit 3 }
          }
        """
        r=subprocess.run([system,'-NoProfile','-NonInteractive','-Command',check],
                         env=dict(os.environ,CHECK_PATH=str(backup)),capture_output=True)
        self.assertEqual(r.returncode,0)

    def test_readonly(self):
        self.path.chmod(0o444)
        try:
            with self.assertRaisesRegex(ValueError,'CONFIG_READ_ONLY'):
                self.apply()
            self.assertEqual(self.path.read_bytes(),self.before)
        finally:
            self.path.chmod(0o666)

    def test_policy_changed_during_repair(self):
        self.guard.side_effect=[['before'],['after']]
        with self.assertRaisesRegex(ValueError,'DESKTOP_OR_POLICY_CHANGED'):
            self.apply()
        self.assertEqual(self.path.read_bytes(),self.before)
        self.assertFalse(list(self.path.parent.glob('.config.toml.tmp-*')))

    def test_unknown_receipt(self):
        pending=self.home/'.codex/antigravity-bridge/outbound-deliveries'
        pending.mkdir(parents=True)
        file=pending/(str(uuid.uuid4())+'.json')
        for status in ['unknown','sent_unconfirmed','awaiting_approval']:
            file.write_text(json.dumps(dict(status=status)))
            with self.assertRaisesRegex(ValueError,'DELIVERY_UNRESOLVED'):
                self.apply('--confirm-idle')

    def test_custom_registration(self):
        src=setup.package(self.root)/'src'
        for edit in [dict(env_vars=['EXTRA']),dict(startup_timeout_sec=30),dict(tools={'send':{'approval_mode':'ask'}})]:
            entries=dict(self.items)
            entries[rc.SERVERS[0]]={**entries[rc.SERVERS[0]],**edit}
            with self.assertRaises(ValueError):
                recovery.entries_for(entries,src,self.files['policy'])

    @unittest.skipUnless(UPSTREAM,'Run tests/run.py for the isolated upstream package')
    def test_complete_guard_and_revocation(self):
        import desktop_check
        src=setup.package(self.root)/'src'
        shutil.copytree(Path(UPSTREAM).parent,src.parent,dirs_exist_ok=True)
        for name in ('antigravity-bridge.mjs','antigravity-outbound-targets.mjs'):
            shutil.copyfile(setup.HERE/name,src/name)
        policy=self.files['policy']
        policy.unlink()
        setup.initial_scope(self.root,policy,self.project,True)
        self.files['codex'].parent.joinpath('.codex-global-state.json').write_text(
            json.dumps({'local-projects':{'one':{'rootPaths':[str(self.project)]}}}),encoding='utf8')
        settings=json.loads(self.files['settings'].read_bytes())
        settings['userSettings']=dict(permissionGrantsV2Migrated=True,sandboxEnabledAtV2Migration=True)
        self.files['settings'].write_text(json.dumps(settings),encoding='utf8')
        projects=self.files['settings'].parent/'projects'
        projects.mkdir()
        key=str(uuid.uuid4())
        (projects/(key+'.json')).write_text(json.dumps(dict(id=key,settings={},permissionGrants={'v2Migrated':True},
            projectResources={'resources':[{'folderUri':self.project.as_uri()}]})),encoding='utf8')
        self.guard.side_effect=full_guard
        self.path.write_bytes(rc.render(self.before,self.items))
        with patch.object(desktop_check,'check_cli'):
            self.invoke('refresh')
            self.path.write_bytes(self.before)
            self.invoke('plan','--repair-codex')
            mcp=self.files['mcp']
            endpoint=json.loads(mcp.read_bytes())
            endpoint['mcpServers']['agent-bridge']['disabled']=True
            mcp.write_text(json.dumps(endpoint),encoding='utf8')
            with self.assertRaisesRegex(ValueError,'COMPANION_DISABLED'):
                self.apply()
            self.assertEqual(self.path.read_bytes(),self.before)
            mcp.write_bytes(self.original['mcp'])
            self.apply()
            self.invoke('diagnose')
            backup,=self.local.glob('bridge-backup-*')
            self.invoke('undo-repair','--backup',str(backup))
            self.assertEqual(self.path.read_bytes(),self.before)
            setup.command(['node',setup.project_tool(self.root),'revoke',self.project,'--file',policy])
            denied=policy.read_bytes()
            with self.assertRaises(ValueError):
                self.apply()
            self.assertEqual(policy.read_bytes(),denied)
            self.assertEqual(self.path.read_bytes(),self.before)

    def test_postcheck_restores_original(self):
        self.identity.side_effect=['user-a','user-a','different']
        with self.assertRaisesRegex(ValueError,'IDENTITY_OR_INSTALLATION_CHANGED'):
            self.apply()
        self.assertEqual(self.path.read_bytes(),self.before)


if __name__=='__main__':
    with redirect_stdout(StringIO()):
        unittest.main()
