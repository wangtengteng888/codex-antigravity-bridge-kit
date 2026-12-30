import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { registerHooks } from 'node:module';
import { pathToFileURL } from 'node:url';

const file = 'antigravity-outbound-targets.mjs';
const upstream = pathToFileURL(path.join(process.env.BRIDGE_SRC, file)).href;
const candidate = new URL('../'+file,import.meta.url);
const hooks = registerHooks({load(url,ctx,next) {
  if (url === upstream && !process.env.TEST_BASELINE)
    return {format:'module',shortCircuit:true,source:fs.readFileSync(candidate,'utf8')};
  return next(url,ctx);
}});
const { createAntigravityOutboundTargets } = await import(upstream);
hooks.deregister();

function fixture(t, op='create_thread') {
  const root=fs.mkdtempSync(path.join(os.tmpdir(),'restore-test-'));
  t.after(()=>fs.rmSync(root,{recursive:true,force:true}));
  const cwd=path.join(root,'removed');
  const store=path.join(root,'outbound-deliveries');
  fs.mkdirSync(store);
  const request=randomUUID(), id=randomUUID(), threadId=randomUUID();
  const sender={provider:'antigravity', id, conversationId:id, mode:'prompting',cwd,permissionFingerprint:'test'};
  const observation={cwd,expectedCwd:cwd,threadId,sender,operation:op,accountContext:{codex:'demo'}};
  const delivery={requestId:request,cwd,surface:'codex',sender:{provider:'antigravity',id},conversationId:threadId,
    operation:op==='create_thread'?'create_agent_task':'send_to_agent_task',
    status:'reply_received',accountFingerprint:'demo',result:{threadId,completed:true,codexObservationDurable:true,
      status:'reply_received',source:'codex_desktop_rollout',accountContext:{codex:'demo'}}};
  const state={receipts:[],peer:null,codexReceipts:[[request,observation]]};
  const receipt=path.join(store,request+'.json');
  const make=()=>createAntigravityOutboundTargets({relay:{},observationDirectory:path.join(root,'codex-observations'),
    roots:{capture:()=>({}),recheck:()=>{}}});
  function restore() {
    fs.writeFileSync(receipt,JSON.stringify(delivery));
    const target=make();
    target.restoreReloadState(state);
    return target;
  }
  return {state,observation,delivery,receipt,restore,make,root};
}

for (const op of ['create_thread','send_message_to_thread']) {
  test(op+' retires only a completed missing-folder observation, preserving disk and active scope',async t=>{
    const x=fixture(t,op);
    const live=structuredClone(x.observation);
    live.sender.cwd=live.cwd=live.expectedCwd=x.root;
    const key=randomUUID();
    x.state.codexReceipts.push([key,live]);
    const target=x.restore();
    await target.quiesce();
    assert.deepEqual(target.exportReloadState().codexReceipts.map(p=>p[0]),[key]);
    assert.deepEqual(JSON.parse(fs.readFileSync(x.receipt)),x.delivery);
  });
}
for(const [name,change] of Object.entries({
  pending:x=>x.delivery.status='accepted',
  unconfirmed:x=>x.delivery.result.completed=false,
  volatile:x=>x.delivery.result.codexObservationDurable=false,
  sender:x=>x.delivery.sender.id=randomUUID(),
  thread:x=>x.delivery.conversationId=randomUUID(),
  account:x=>x.delivery.accountFingerprint='other',
  missingAccount:x=>delete x.observation.accountContext.codex,
  crossProject:x=>x.observation.sender.cwd=x.root,
  unexpectedOperation:x=>x.delivery.operation='send_to_agent_task',
  duplicate:x=>x.state.codexReceipts.push(...x.state.codexReceipts),
  wrongId:x=>x.delivery.requestId=randomUUID(),
  unrelated:x=>x.delivery.cwd=x.root,
  malformed:x=>x.observation.sender.permissionFingerprint='',
  unexpectedSource:x=>x.delivery.result.source='other',
})) test('reject '+name,t=>{
  const x=fixture(t); change(x); assert.throws(x.restore);
});
test('no matching evidence remains blocked',t=>{
  const x=fixture(t);assert.throws(()=>x.make().restoreReloadState(x.state),/ownership/);
});
test('existing workspace with policy rejection remains blocked',t=>{
  const x=fixture(t);fs.mkdirSync(x.observation.cwd);x.restore();
  const target=createAntigravityOutboundTargets({relay:{},observationDirectory:path.join(x.root,'codex-observations'),
    roots:{capture(){throw Error('denied')}}});
  assert.throws(()=>target.restoreReloadState(x.state),/ownership/);
});

for(const [name,change] of Object.entries({
  resultThread:x=>x.delivery.result.threadId=randomUUID(),
  resultAccount:x=>x.delivery.result.accountContext.codex='different',
  provider:x=>x.delivery.sender.provider='other',
  tombstone:x=>delete x.delivery.result,
  noReply:x=>x.delivery.status=x.delivery.result.status='completed',
  worktree:x=>x.observation.sender.cwd=path.join(x.root,'other'),
  notDirectory:x=>{
    const f=path.join(x.root,'plain');fs.writeFileSync(f,'test');
    x.observation.sender.cwd=x.observation.cwd=x.observation.expectedCwd=x.delivery.cwd=path.join(f,'nested');
  }
})) test('deny irregular evidence: '+name,t=>{
  const x=fixture(t); change(x); assert.throws(x.restore);
});
test('atomic when one observation lacks durable proof',async t=>{
  const x=fixture(t);
  fs.writeFileSync(x.receipt,JSON.stringify(x.delivery));
  const target=x.make();
  x.state.codexReceipts.push([randomUUID(),structuredClone(x.observation)]);
  assert.throws(()=>target.restoreReloadState(x.state),/ownership/);
  await target.quiesce();
  assert.equal(target.exportReloadState().codexReceipts,undefined);
});
test('reject hard-linked fixture receipt',t=>{
  const x=fixture(t);
  fs.writeFileSync(x.receipt,JSON.stringify(x.delivery));
  fs.linkSync(x.receipt,x.receipt+'.copy');
  assert.throws(()=>x.make().restoreReloadState(x.state),/ownership/);
});
test('reject absent evidence directory',t=>{
  const x=fixture(t);fs.rmdirSync(path.dirname(x.receipt));
  assert.throws(()=>x.make().restoreReloadState(x.state),/ownership/);
  assert.equal(fs.existsSync(path.dirname(x.receipt)),false);
});
