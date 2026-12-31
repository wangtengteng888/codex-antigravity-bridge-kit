"""Isolated native profile fixtures, no desktop dispatch."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from io import StringIO

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_receipts import receipt, OPS
from hashlib import sha256
from desktop_check import match, settings, BROWSER, PREFIX, PRESET
from project_browser import change, DISABLED


def save(f, d):
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(d), encoding='utf8')


class Desktop(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = h = Path(temp.name)
        self.p = h/'项目 A'
        self.p.mkdir()
        self.other = h/'another'/'项目 A'
        self.other.mkdir(parents=True)
        self.state = h/'.codex/.codex-global-state.json'
        self.root = h/'.gemini/config'
        self.scope = self.root/'projects'/(str(uuid.uuid4())+'.json')
        self.global_file = self.root/'config.json'
        self.s = dict(permissionGrantsV2Migrated=True, sandboxEnabledAtV2Migration=False,
                      permissionPreset=PRESET+'TURBO', enableTerminalSandbox=True,
                      autoExecutionPolicy='CASCADE_COMMANDS_AUTO_EXECUTION_OFF',
                      nonWorkspaceFileAccessPolicy='AGENT_SETTING_POLICY_ASK')
        self.g = {'userSettings':self.s}
        save(self.global_file, self.g)
        self.a = dict(id=self.scope.stem,settings={},permissionGrants={'v2Migrated':True},
                      projectResources={'resources':[{'folderUri':self.p.as_uri()}]})
        save(self.scope, self.a)
        self.c = {'local-projects':{'a':{'rootPaths':[str(self.p)]}}}
        save(self.state, self.c)

    def test_exact_chinese(self):
        self.assertEqual(match(self.home,self.p)[0],self.scope)

    def test_same_name_different_path(self):
        self.a['projectResources']['resources'][0]['folderUri']=self.other.as_uri()
        save(self.scope,self.a)
        with self.assertRaisesRegex(ValueError,'ANTIGRAVITY_PROJECT_MISSING'):
            match(self.home,self.p)

    def test_sidecar(self):
        save(self.scope,dict(self.a,sidecar={}))
        with self.assertRaisesRegex(ValueError,'ANTIGRAVITY_PROJECT_MISSING'):
            match(self.home,self.p)

    def test_missing_codex(self):
        save(self.state,{'local-projects':{}})
        with self.assertRaisesRegex(ValueError,'CODEX_PROJECT_MISSING'):
            match(self.home,self.p)

    def test_duplicate(self):
        u=str(uuid.uuid4())
        save(self.scope.with_name(u+'.json'),dict(self.a,id=u))
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS'):
            match(self.home,self.p)

    def test_missing_policy(self):
        with self.assertRaisesRegex(ValueError,'BROWSER_POLICY_MISSING'):
            settings(self.g,self.a)

    def test_migrated_defaults(self):
        self.assertEqual(settings({'userSettings':dict(permissionGrantsV2Migrated=True,
            sandboxEnabledAtV2Migration=True)},self.a),'migrated-defaults')

    def test_existing_policy_preserved(self):
        self.s[BROWSER]=PREFIX+'ALWAYS_ASK'
        save(self.global_file,self.g)
        with self.assertRaisesRegex(ValueError,'EXISTING_BROWSER_POLICY'):
            change(self.home,self.home,self.p)
        self.assertEqual(json.loads(self.scope.read_bytes()),self.a)

    def test_disable_idempotent_restore(self):
        old=self.scope.read_bytes()
        global_old=self.global_file.read_bytes()
        change(self.home,self.home,self.p)
        change(self.home,self.home,self.p)
        backups=list(self.home.glob('bridge-backup-*'))
        self.assertEqual(len(backups),1)
        self.assertEqual(json.loads(self.scope.read_bytes())['settings'],{BROWSER:DISABLED})
        change(self.home,self.home,self.p,backups[0])
        self.assertEqual(self.scope.read_bytes(),old)
        self.assertEqual(self.global_file.read_bytes(),global_old)

    def test_rollback_drift(self):
        change(self.home,self.home,self.p)
        backup=next(self.home.glob('bridge-backup-*'))
        save(self.scope,dict(json.loads(self.scope.read_bytes()),other=True))
        with self.assertRaisesRegex(ValueError,'PROJECT_CHANGED'):
            change(self.home,self.home,self.p,backup)

    def test_explicit_distrust(self):
        (self.state.parent/'config.toml').write_text('[projects.'+json.dumps(str(self.p))+']\ntrust_level="untrusted"\n')
        with self.assertRaisesRegex(ValueError,'TRUST_REVIEW'):
            match(self.home,self.p)



    def test_codex_repeated_root(self):
        self.c['local-projects']['b']=self.c['local-projects']['a']
        save(self.state,self.c)
        with self.assertRaisesRegex(ValueError,'CODEX_PROJECT_AMBIGUOUS'):
            match(self.home,self.p)

    def test_project_grant_rules(self):
        self.a['settings'][BROWSER]=DISABLED
        self.a['permissionGrants']['permissionGrants']={'deny':['specific-tool']}
        self.assertEqual(settings(self.g,self.a),'explicit')
        self.assertEqual(self.a['permissionGrants']['permissionGrants']['deny'],['specific-tool'])
        self.a['permissionGrants']['permissionGrants']={'allow':True}
        with self.assertRaisesRegex(ValueError,'TOOL_GRANTS_UNSUPPORTED'):
            settings(self.g,self.a)

    def test_reverse_receipt_integrity(self):
        req=str(uuid.uuid4())
        code='A1B2C3D4'
        f=self.home/'.codex/antigravity-bridge/outbound-deliveries'/(req+'.json')
        data=dict(requestId=req,operation=OPS[2],cwd=str(self.p),surface='codex',status='accepted',
                  result=dict(completed=True,source='codex_desktop_rollout',
                              replySha256=sha256(code.encode()).hexdigest(),assistantItems=[{'text':code}]))
        save(f,data)
        with self.assertRaisesRegex(ValueError,'NO_FINAL_REPLY'):
            receipt(self.home,self.p,req,code,OPS[2])
        data['status']='reply_received'
        save(f,data)
        self.assertEqual(receipt(self.home,self.p,req,code,OPS[2]),data)
        with self.assertRaisesRegex(ValueError,'WRONG_REQUEST'):
            receipt(self.home,self.other,req,code,OPS[2])
        data['result']['replySha256']='0'*64
        save(f,data)
        with self.assertRaisesRegex(ValueError,'REPLY_MISMATCH'):
            receipt(self.home,self.p,req,code,OPS[2])

if __name__=='__main__':
    with redirect_stdout(StringIO()):
        unittest.main()
