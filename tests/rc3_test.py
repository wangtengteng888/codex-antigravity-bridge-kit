"""RC3 regression cases. All settings and receipts are disposable fixtures."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import hashlib
import json
import os
import sqlite3
import sys
import unittest
import uuid
from unittest.mock import patch

import desktop_test as fixtures
from desktop_test import save
import desktop_check as dc
import check_receipts as cr
import setup


class WindowsProfile(unittest.TestCase):
    setUp = fixtures.Desktop.setUp

    def store(self, value):
        self.db = self.state.with_suffix('.sqlite')
        conn = sqlite3.connect(self.db)
        try:
            conn.execute('create table settings(scope text,key text,value text)')
            conn.execute('insert into settings values (?,?,?)', ('global','local-projects',json.dumps(value)))
            conn.commit()
        finally:
            conn.close()

    def test_current_database_wins(self):
        self.store(self.c['local-projects'])
        save(self.state, {'local-projects': {}})
        before = self.db.read_bytes()
        self.assertEqual(dc.match(self.home,self.p)[0], self.scope)
        self.assertEqual(self.db.read_bytes(),before)

    def test_stale_json_cannot_authorize(self):
        self.store({})
        with self.assertRaisesRegex(ValueError,'CODEX_PROJECT_MISSING'):
            dc.match(self.home,self.p)

    def test_damaged_database_never_falls_back(self):
        self.state.with_suffix('.sqlite').write_bytes(b'damaged')
        with self.assertRaisesRegex(ValueError,'CODEX_STATE'):
            dc.match(self.home,self.p)

    def test_duplicate_desktop_project(self):
        self.store({'a':{'rootPaths':[str(self.p)]},'b':{'rootPaths':[str(self.p).upper()]}})
        with self.assertRaisesRegex(ValueError,'AMBIGUOUS'):
            dc.match(self.home,self.p)

    def test_migration_needs_settings_object(self):
        defaults = {'userSettings':dict(permissionGrantsV2Migrated=True,sandboxEnabledAtV2Migration=True)}
        del self.a['settings']
        with self.assertRaises(ValueError):
            dc.settings(defaults,self.a)
        self.a['settings']={}
        self.assertEqual(dc.settings(defaults,self.a),'migrated-defaults')

    def test_null_review_is_not_absent(self):
        self.a['settings']={dc.BROWSER:dc.PREFIX+'DISABLED','artifactReviewMode':None}
        with self.assertRaises(ValueError):
            dc.settings(self.g,self.a)

    def test_null_browser_falls_back_to_global(self):
        self.s[dc.BROWSER]=dc.PREFIX+'ALWAYS_ASK'
        self.a['settings']={dc.BROWSER:None}
        self.assertEqual(dc.settings(self.g,self.a),'explicit')

    def test_selected_native_cli_handles_login(self):
        src=self.home/'src'
        src.mkdir()
        (src/'platform.mjs').write_bytes(b'fixture')
        exe=self.home/'native codex.exe'
        shim=self.home/'codex.cmd'
        save(self.home/'node_modules/@openai/codex/package.json',{'version':'0.1.0'})
        def run(cmd, **kw):
            if cmd[0]=='node':
                return dc.subprocess.CompletedProcess(cmd,0,str(exe).encode())
            self.assertEqual(cmd[0],exe)
            if cmd[1:]==['--version']:
                return dc.subprocess.CompletedProcess(cmd,0,b'codex-cli 0.2.0')
            self.assertEqual(cmd[1:],['login','status'])
            return dc.subprocess.CompletedProcess(cmd,0)
        with patch.object(dc,'sha',return_value='4af2583d7511ba931e7605a4d1587e83b9d80a3e0a40f0eef45c584e9ac9d66a'), \
             patch.object(dc.shutil,'which',return_value=str(shim)), \
             patch.object(dc.subprocess,'run',side_effect=run) as calls, redirect_stdout(StringIO()) as output:
            dc.check_cli(src)
            self.assertEqual(calls.call_count,3)
            self.assertIn('CLI_VERSION_DIFFERENCE',output.getvalue())

    def test_native_transcript_requires_exact_reply_and_completion(self):
        module=self.home/'fixture reader.mjs'
        module.write_text("""
          export async function readAntigravityTranscript({conversationId,limit}) {
            return {available: limit===50, trajectoryId:conversationId, messages:[
              {index:2,role:'user',content:'reply SAMPLE'},
              {index:3,role:'assistant',content:'SAMPLE',completedAt:'2026-01-01T00:00:00Z'},
              {index:4,role:'assistant',content:'SAMPLE'},
              {index:5,role:'assistant',content:'SAMPLE plus',completedAt:'2026-01-01T00:01:00Z'}
            ]}
          }
        """,encoding='utf8')
        key=str(uuid.uuid4())
        r=dict(projectId='fixture',conversationId=key,trajectoryId=key,rootStepIndex=2,replyStepIndex=3)
        with self.assertRaisesRegex(ValueError,'UNKNOWN_TRANSCRIPT_READER'):
            cr.antigravity_time(module,r,'SAMPLE','fixture')
        with patch.object(cr,'sha',return_value='8182f17cc440b030ea9adc457a6ed058ce46ed4a0f16ca719148b780de454727'):
            self.assertEqual(cr.antigravity_time(module,r,'SAMPLE','fixture'),'2026-01-01T00:00:00.000Z')
            for index in [4,5]:
                with self.assertRaisesRegex(ValueError,'NATIVE_TRANSCRIPT_UNAVAILABLE_OR_MISMATCH'):
                    cr.antigravity_time(module,dict(r,replyStepIndex=index),'SAMPLE','fixture')

    def test_codex_native_completion(self):
        thread,turn=str(uuid.uuid4()),str(uuid.uuid4())
        result={'threadId':thread,'turnId':turn}
        path=self.home/'.codex/sessions'/('rollout-test-'+thread+'.jsonl')
        path.parent.mkdir()
        stamp='2026-01-01T00:00:00Z'
        rows=[('session_meta',dict(id=thread,cwd=str(self.p))),
              ('event_msg',dict(type='task_started',turn_id=turn)),
              ('response_item',dict(type='function_call_output',namespace='codex_app',
                                    name='create_thread',output='TEST123')),
              ('response_item',dict(type='message',role='assistant',phase='final_answer',
                                    content=[dict(text='TEST123')])),
              ('event_msg',dict(type='task_complete',turn_id=turn,last_agent_message='TEST123'))]
        def check():
            path.write_text(''.join(json.dumps(dict(type=k,payload=v,timestamp=stamp))+'\n'
                                    for k,v in rows),encoding='utf8')
            return cr.codex_time(self.home,self.p,result,'TEST123',cr.OPS[2])
        self.assertEqual(check(),stamp)
        rows.pop()
        with self.assertRaisesRegex(ValueError,'NATIVE_TURN_INCOMPLETE'):
            check()

    def test_plan_reaches_desktop_before_registration(self):
        local=self.home/'local'
        local.mkdir()
        env=dict(LOCALAPPDATA=str(local),SystemRoot=os.environ['SystemRoot'],
                 PATH=os.environ['PATH'],PATHEXT=os.environ['PATHEXT'])
        stage=self.home/'stage'
        stage.mkdir()
        with patch.object(Path,'home',return_value=self.home), patch.dict(os.environ,env,clear=True), \
             patch.object(sys,'argv',['setup.py','plan','--project',str(self.p)]), \
             patch.object(setup,'candidate') as candidate, patch.object(setup,'initial_scope'), \
             patch.object(setup,'command',return_value='{"changed":[]}'), \
             patch.object(dc,'check_cli') as cli, patch.object(setup,'registration_plan') as reg, \
             patch.object(setup,'private_backup') as backup:
            candidate.return_value.__enter__.return_value=stage
            with self.assertRaisesRegex(ValueError,'BROWSER_POLICY_MISSING'):
                setup.main()
            cli.assert_called_once()
            reg.assert_not_called()
            self.a['settings'][dc.BROWSER]=dc.PREFIX+'ALWAYS_ASK'
            save(self.scope,self.a)
            setup.main()
            reg.assert_called_once()
            backup.assert_not_called()


class ReceiptChain(unittest.TestCase):
    setUp = fixtures.Desktop.setUp

    def cycle(self, fault='', count=4):
        ids=[str(uuid.uuid4()) for _ in range(count)]
        codes=['SAMPLE'+str(i) for i in range(count)]
        ag, cd, sender = [str(uuid.uuid4()) for _ in range(3)]
        extra=(cr.OPS[1],cr.OPS[3])
        ops=extra if count==2 else cr.OPS+extra
        for i,(req,code,op) in enumerate(zip(ids,codes,ops)):
            forward=op in cr.OPS[:2]
            dest=ag if forward else cd
            if fault=='redirect' and i==5:
                dest=str(uuid.uuid4())
            result=dict(status='reply_received',completed=True,
                        replySha256=hashlib.sha256(code.encode()).hexdigest())
            if forward:
                result.update(conversationId=dest,reply=code,source='native-transcript',
                              rootStepIndex=i*2,replyStepIndex=i*2+1)
            else:
                result.update(threadId=dest,turnId=str(uuid.uuid4()),target='codex',
                              codexObservationDurable=True,source='codex_desktop_rollout',
                              assistantItems=[{'text':code}])
            if fault=='outer' and i==3:
                dest=str(uuid.uuid4())
            if fault=='pending' and i==2:
                result['status']='accepted'
            if fault=='durability' and i==2:
                result['codexObservationDurable']=False
            folder='desktop-deliveries' if forward else 'outbound-deliveries'
            data=dict(requestId=req,operation=op,cwd=str(self.p),conversationId=dest,
                      status='reply_received',surface='desktop' if forward else 'codex',
                      sender=dict(provider='codex' if forward else 'antigravity',id=sender if forward else ag),
                      result=result)
            save(self.home/'.codex/antigravity-bridge'/folder/(req+'.json'),data)

        def stamp(code):
            i=0 if fault=='reversed' and code==codes[3] else codes.index(code)
            return f'2026-01-01T00:00:0{i}Z'

        with patch.object(cr,'antigravity_time',side_effect=lambda m,r,c,p:stamp(c)), \
             patch.object(cr,'codex_time',side_effect=lambda h,p,r,c,o:stamp(c)):
            cr.check(self.home,self.p,dict(requests=ids,codes=codes),count!=4)

    def test_four_and_six(self):
        self.cycle()
        self.cycle(count=6)

    def test_followup_needs_originals(self):
        with self.assertRaises(ValueError):
            self.cycle(count=2)

    def test_wrong_target(self):
        with self.assertRaises(ValueError):
            self.cycle('redirect',6)

    def test_top_id(self):
        with self.assertRaises(ValueError):
            self.cycle('outer')

    def test_unfinished(self):
        with self.assertRaises(ValueError):
            self.cycle('pending')

    def test_not_persisted(self):
        with self.assertRaises(ValueError):
            self.cycle('durability')

    def test_reversed(self):
        with self.assertRaises(ValueError):
            self.cycle('reversed')


if __name__=='__main__':
    with redirect_stdout(StringIO()):
        unittest.main()
