// Offline regression. Run with python -B tests/run.py. Real functions, simulated desktop I/O.
const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const base=path.resolve(process.env.UPSTREAM_SRC);
const kit=path.resolve(__dirname,'..');
const src=path.resolve(process.env.BRIDGE_SRC);
const load=(dir,file)=>fs.readFileSync(path.join(dir,'antigravity-'+file+'.mjs'),'utf8');
function cut(code,from,to){let i=code.indexOf(from),j=code.indexOf(to,i+from.length);assert(i>=0&&j>i,from);return code.slice(i,j)}
function run(code,env,expr){return Function(...Object.keys(env),'"use strict";\n'+code+'\nreturn '+expr)(...Object.values(env))}
const no=()=>{},fail=msg=>new Error(msg),delay=async()=>{},identity={id:'fixture',provider:'antigravity',accountFingerprint:'synthetic',cwd:'X:/fixture'};
const id='12345678-1111-4111-8111-123456789012',thread='12345678-1111-4111-8111-123456789013';
const uuid=/^[\da-f-]{36}$/i,stop=load(src,'desktop').match(/export (const DESKTOP_STOP_CODES = .*;)/)[1];
function forward(d,status='accepted'){
 const s=load(d,'bridge'),disk={requestId:id,sender:identity,status,result:{completed:false}},m={calls:0,extra:0,disk};
 const env={assertDesktopReceipt:no,owns:(v,t)=>assert.equal(v.sender.id,t.id),sender:async()=>identity,sameSender:(a,b)=>a===b,
 delay,callAntigravityDesktop:async q=>{assert.equal(q.operation,'receipt');assert.equal(q.requestId,id);if(++m.calls===2)m.disk=done();return m.disk},
 observeAntigravityDelivery:async()=>{m.extra++;return done()},unsettledDeliveryError:e=>e};
 function done(){return {...disk,status:'reply_received',result:{completed:true,reply:'fixture1'}}}
 const x=run(stop+s.match(/const TERMINAL_DELIVERY_STATUSES = .*;/)[0]+cut(s,'async function verifyDesktopReceipt','async function readDiskDesktopReceipt')+
 cut(s,'async function readOwnedReceipt','async function listDesktopRecipients'),env,'({readOwnedReceipt,waitForDelivery})');
 return Object.assign(m,{once:()=>x.readOwnedReceipt('desktop',id,identity),wait:(v,signal)=>x.waitForDelivery(v,{requestId:id,identity,surface:'desktop',waitSec:1,extra:{signal}})});
}
test('3.2.5 reproduces online response ahead of disk',async()=>{let f=forward(base);assert.equal((await f.once()).status,'reply_received');assert.equal(f.disk.status,'accepted');assert.equal(f.extra,1)});
for(const state of ['accepted','unknown','sent_unconfirmed']){
 test('V8 '+state+' waits until sidecar commits and never dispatches',async()=>{
 const f=forward(kit,state),first=await f.once();assert.equal(first.status,state);assert.equal(first.replyObservation.retrySafe,false);
 const last=await f.wait(first);assert.equal(last.status,'reply_received');assert.deepEqual(last,f.disk);assert.equal(f.extra,0);assert.equal(f.calls,2)})}
test('V8 aborted wait stops after first request',async()=>{let f=forward(kit);assert.equal((await f.wait(await f.once(),{aborted:true})).status,'accepted');assert.equal(f.calls,1)});
function reverse(d,operation='create_thread',mode='slow'){
 const s=load(d,'outbound-targets'),o=load(src,'outbound-bridge'),m={lists:0,reads:0,refresh:0,checks:0},cwd=identity.cwd;
 const receipt={operation,sender:identity,cwd,threadId:thread,executorThreadId:'relay',turnId:id};
 let rec={sender:identity,surface:'codex',status:'accepted',conversationId:thread,requestId:id,cwd,result:{codexTracked:true}};
 const ctx={cwd,identity,check:async()=>{m.checks++}};
 const env={operation:()=>ctx,UUID:uuid,hasValidStoredScope:()=>true,assertAccounts:no,loadCodexReceipt:k=>{assert.equal(k,id);return receipt},
 projects:async()=>({}),blocked:fail,request:async(c,op)=>{assert.equal(op,'list_threads');m.lists++;
 return mode==='bad'?{}:{threads:mode==='slow'&&m.lists>1?[{id:thread,cwd}]:[]}},
 captureTargetScope:no,recheckTargetScope:no,threadRecord:x=>x,sameDirectory:(a,b)=>a===b,
 relay:{requestDesktop:async(op,q)=>{assert.equal(op,'read_thread');assert.equal(q.threadId,thread);m.reads++;return {result:{thread:{id:thread,cwd},turns:[{id}]}}}},
 options:{},resolveCodexNativeCreationResponse:()=>({turnId:id,text:'fixture2',source:'synthetic'}),isCompletedTurn:()=>true};
 const targets=run(cut(s,'function completedCodexTurn','async function beforeDispatch')+cut(s,'async function codexRecipient','function claudeRecipient')+
 cut(s,'async function read({ target','async function close()'),env,'({read,codexRecipient})');
 const deliveries={readStable:async k=>{assert.equal(k,id);return rec},refresh:async(k,fn)=>{assert.equal(k,id);m.refresh++;return rec=fn()}};
 const api=run(o.match(/const TERMINAL_OUTBOUND = .*;/)[0]+cut(o,'async function readOnce','async function waitForOutbound')+cut(o,'async function observeOutbound','register("agent_bridge_status"'),
 {deliveries,targets,delay,projectScope:no,recheck:()=>ctx.check,codexBinding:no,matchesCodexReceiptAccount:()=>true},'({readOnce,observeOutbound})');
 return Object.assign(m,{once:()=>api.readOnce(id,identity),sendCheck:()=>targets.codexRecipient(ctx,thread,{sending:true,observingCreation:true}),
 wait:(signal)=>api.observeOutbound(rec,id,identity,1,{signal}),stored:()=>rec});
}
test('3.2.5 reproduces error when newly created task is not listed',async()=>{await assert.rejects(reverse(base).once(),/existing recent or pinned/)});
test('V8 missing created task gives pending without read or re-create',async()=>{let a=reverse(kit),r=await a.once();assert.equal(r.replyObservation.code,'CODEX_CREATED_TASK_NOT_LISTED');assert.equal(r.replyObservation.retrySafe,false);assert.equal(a.reads,0);assert.equal(a.refresh,0)});
test('V8 second list sees same task and saves the reply',async()=>{let a=reverse(kit),r=await a.wait();assert.equal(r.status,'reply_received');assert.equal(r.reply,'fixture2');assert.equal(a.lists,2);assert.equal(a.reads,1);assert.equal(a.refresh,1);assert.deepEqual(a.stored(),r)});
test('V8 send lookup must still fail on missing task',async()=>{await assert.rejects(reverse(kit).sendCheck(),/existing recent or pinned/)});
test('V8 existing task receipt still fails on missing task',async()=>{await assert.rejects(reverse(kit,'send').once(),/existing recent or pinned/)});
test('V8 malformed list rejected',async()=>{await assert.rejects(reverse(kit,'create_thread','bad').once(),/inventory is unavailable/)});
test('V8 stops polling when aborted',async()=>{let a=reverse(kit),r=await a.wait({aborted:true});assert.equal(r.status,'accepted');assert.equal(a.lists,1);assert.equal(a.reads,0)});
