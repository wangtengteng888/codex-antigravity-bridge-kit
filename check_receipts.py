"""Correlate local desktop test receipts without printing private prompts or full IDs."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from desktop_check import match
from setup import verify, package, project_path
from install import read, safe, require, sha

OPS = ('create','send','create_agent_task','send_to_agent_task')


def uid(value):
    require(isinstance(value,str) and str(uuid.UUID(value)) == value, 'BAD_ID')
    return value


def receipt(home, project, req, code, op):
    forward = op in OPS[:2]
    folder = 'desktop-deliveries' if forward else 'outbound-deliveries'
    f = home/'.codex/antigravity-bridge'/folder/(uid(req)+'.json')
    require(f.exists(), 'RECEIPT_MISSING: query original ID only')
    v = json.loads(read(f))
    require(v['requestId']==req and v['operation']==op and Path(v['cwd'])==project,'WRONG_REQUEST')
    require(v['surface']==('desktop' if forward else 'codex'), 'NOT_DESKTOP')
    require(v['status']=='reply_received', 'NO_FINAL_REPLY: query original ID only')
    r=v['result']
    source='native-transcript' if forward else 'codex_desktop_rollout'
    require(r['completed'] is True and r['source']==source, 'NOT_COMPLETED_OR_WRONG_SOURCE')
    if 'status' in r:
        require(r['status']=='reply_received', 'NOT_COMPLETED_OR_WRONG_SOURCE')
    text=r['reply'] if forward else '\n\n'.join(z['text'] for z in r['assistantItems'])
    require(text==code and hashlib.sha256(text.encode()).hexdigest()==r['replySha256'],'REPLY_MISMATCH')
    return v


def codex_time(home, project, result, code, op):
    thread, turn = uid(result['threadId']), uid(result['turnId'])
    root=safe(home/'.codex/sessions',True)
    files=list(root.rglob('rollout-*-'+thread+'.jsonl'))
    require(len(files)==1,'ROLLOUT_MISSING_OR_AMBIGUOUS')
    file=safe(files[0])
    active=dispatch=final=False
    with file.open(encoding='utf-8') as stream:
        meta=json.loads(next(stream))
        require(meta['type']=='session_meta' and meta['payload']['id']==thread and
                Path(meta['payload']['cwd'])==project,'WRONG_THREAD')
        for line in stream:
            row=json.loads(line)
            p=row.get('payload',{})
            k=p.get('type')
            if row['type']=='event_msg' and k=='task_started':
                active=p['turn_id']==turn
            if not active:
                continue
            if k=='function_call_output' and p.get('namespace')=='codex_app':
                expected='create_thread' if op==OPS[2] else 'send_message_to_thread'
                dispatch |= p.get('name')==expected and code in str(p.get('output',''))
            if k=='message' and p.get('role')=='assistant' and p.get('phase')=='final_answer':
                final=''.join(z.get('text','') for z in p['content'])==code
            if row['type']=='event_msg' and k=='task_complete' and p['turn_id']==turn:
                require(dispatch and final and p['last_agent_message']==code, 'NATIVE_CODEX_MISMATCH')
                return row['timestamp']
    raise ValueError('NATIVE_TURN_INCOMPLETE')


def antigravity_time(module, result, code, project_id):
    observed=result.get('nativeObservation',{}).get('projectId')
    require(result.get('projectId', observed)==project_id and observed in (None,project_id),'WRONG_NATIVE_PROJECT')
    require(sha(read(module))=='8182f17cc440b030ea9adc457a6ed058ce46ed4a0f16ca719148b780de454727',
            'UNKNOWN_TRANSCRIPT_READER')
    js = """
      import {pathToFileURL} from 'node:url';
      const [file,id,before,after,code,trajectory]=process.argv.slice(1);
      const {readAntigravityTranscript}=await import(pathToFileURL(file));
      const t=await readAntigravityTranscript({conversationId:id,limit:50});
      const prompt=t.messages.find(m=>m.index===Number(before));
      const reply=t.messages.find(m=>m.index===Number(after));
      if(!t.available || t.trajectoryId!==trajectory || prompt?.role!=='user' ||
         !prompt.content.includes(code) || reply?.role!=='assistant' || reply.content!==code ||
         !reply.completedAt || Number(after)<=Number(before))process.exit(2);
      console.log(new Date(reply.completedAt).toISOString());
    """
    res=subprocess.run(['node','--input-type=module','-e',js,module,uid(result['conversationId']),
        str(result['rootStepIndex']),str(result['replyStepIndex']),code,uid(result['trajectoryId'])],
        timeout=20,capture_output=True)
    require(res.returncode==0,'NATIVE_TRANSCRIPT_UNAVAILABLE_OR_MISMATCH')
    return res.stdout.decode().strip()


def parse_iso(value):
    require(isinstance(value, str) and value.strip(), 'BAD_TIMESTAMP')
    try:
        dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        raise ValueError('BAD_TIMESTAMP') from None
    require(dt.tzinfo is not None, 'BAD_TIMESTAMP')
    return dt


def check(home, project, test, followup=False):
    _, desktop=match(home, project)
    module=package(Path(os.environ['LOCALAPPDATA'])/'codex-mcp-bridge')/'src/antigravity-desktop.mjs'
    require(isinstance(test, dict), 'BAD_TEST_SPEC')
    ids,codes=test['requests'],test['codes']
    ops=OPS+(OPS[1],OPS[3]) if followup else OPS
    require(isinstance(ids, list) and isinstance(codes, list)
            and len(ids)==len(codes)==len(ops)==len(set(ids))==len(set(codes)), 'DUPLICATE_OR_MISSING')
    ag=cd=sender=prev_ag_time=prev_cd_time=prev_ag_step=None
    for req,code,op in zip(ids,codes,ops):
        require(isinstance(code, str) and re.fullmatch('[A-Za-z0-9_-]{4,32}',code),'BAD_CODE')
        v=receipt(home,project,req,code,op)
        r=v['result']
        require(isinstance(r, dict) and r.get('completed') is True
                and r.get('status')=='reply_received', 'NOT_COMPLETED_OR_WRONG_STATUS')
        if op in OPS[:2]:
            require(isinstance(v.get('sender'), dict) and v['sender'].get('provider')=='codex', 'FORWARD_SENDER')
            conv=uid(v.get('conversationId'))
            r_conv=uid(r.get('conversationId'))
            snd=uid(v['sender'].get('id'))
            ag=ag or conv
            sender=sender or snd
            require(ag==conv==r_conv and sender==snd and ag!=sender,'FORWARD_ID')
            when=antigravity_time(module,r,code,desktop['id'])
            dt=parse_iso(when)
            before_step, after_step = int(r['rootStepIndex']), int(r['replyStepIndex'])
            require(after_step>before_step, 'FORWARD_CHRONOLOGY')
            if prev_ag_time is not None:
                require(dt>prev_ag_time and before_step>prev_ag_step, 'FORWARD_CHRONOLOGY')
            prev_ag_time=dt
            prev_ag_step=after_step
            target=ag
        else:
            require(r.get('codexObservationDurable') is True, 'REVERSE_NOT_DURABLE')
            require(v.get('target', 'codex')=='codex' and r.get('target')=='codex', 'REVERSE_TARGET')
            require(isinstance(v.get('sender'), dict) and v['sender'].get('provider')=='antigravity', 'REVERSE_SENDER')
            top_conv=uid(v.get('conversationId'))
            thread=uid(r.get('threadId'))
            cd=cd or thread
            require(top_conv==thread==cd and cd!=sender and cd!=ag and uid(v['sender'].get('id'))==ag,'REVERSE_ID')
            when=codex_time(home,project,r,code,op)
            dt=parse_iso(when)
            if prev_cd_time is not None:
                require(dt>prev_cd_time, 'REVERSE_CHRONOLOGY')
            prev_cd_time=dt
            target=cd
        print('PASS',op,req[:8],target[:8],code,r['source'],'nativeCompletedAt='+when)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,required=True)
    parser.add_argument('--test',type=Path,required=True)
    parser.add_argument('--followup',action='store_true')
    args=parser.parse_args()
    try:
        verify()
        home=Path.home()
        check(home,project_path(args.project,home),json.loads(read(args.test.absolute())),args.followup)
    except (ValueError,KeyError,TypeError,AttributeError,StopIteration,OSError,subprocess.SubprocessError) as e:
        sys.exit(str(e) if type(e) is ValueError else type(e).__name__)
