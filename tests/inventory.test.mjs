import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const base=process.env.TEST_BASELINE;
const {inventory}=await import(base?pathToFileURL(path.join(process.env.V7_MODULES,'runtime.mjs')):new URL('../runtime.mjs',import.meta.url));
const src=process.env.BRIDGE_SRC;
const start=new Date().toISOString();
const host=(pid,name,parent=0)=>({pid,name,parent,session:1,start});
const line=(pid,parent,role,sup=false)=>({...host(pid,'node.exe',parent),
 cmd:sup?'node "'+src+'\\mcp-supervisor.mjs" '+role+'.mjs':'node "'+src+'\\'+role+'.mjs"'});
const f='antigravity-bridge',r='native-relay-companion',o='antigravity-outbound-bridge',s='antigravity-sidecar';
const core=[line(11,10,f,true),line(12,11,f),line(13,10,r,true),line(14,13,r),line(21,20,s)];
const ag=[line(22,20,o,true),line(23,22,o)];
const cli=[line(31,30,o,true),line(32,31,o)];
const hosts=[host(10,'codex.exe',9),host(9,'python.exe',8),host(8,'ChatGPT.exe'),host(20,'language_server.exe',19),
 host(19,'Antigravity.exe'),host(30,'agy.exe',29),host(29,'Agents Anywhere.exe')];
function check(rows,tree=hosts,pins={}) {
 const issues=[],warnings=[];
 const records=inventory(rows,src,issues,{hosts:tree,warnings,pins});
 return {issues,warnings,records};
}
function ok(rows){assert.deepEqual(check(rows).issues,[])}
function denied(rows){assert.ok(check(rows).issues.length)}
test('both desktop hosts',()=>ok([...core,...ag]));
test('CLI cannot replace desktop',()=>denied([...core,...cli]));
test('supervisor with incorrect child',()=>denied([...core,ag[0],line(23,22,f),...cli]));
test('no outbound service',()=>denied(core));
test('independent CLI stale -> warning only',()=>{
 const stale=cli.map(x=>({...x,cmd:x.cmd.replace(src,'C:\\old\\src')}));
 const q=check([...core,...ag,...stale]);assert.deepEqual(q.issues,[]);assert.ok(q.warnings.length);
});
test('unknown parent blocks even with other good roles',()=>denied([...core,...ag,{...cli[0],parent:999},cli[1]]));
test('desktop roles split across instances',()=>{
 assert.ok(check([...core,{...ag[0],parent:60},ag[1]],[...hosts,host(60,'Antigravity.exe')]).issues.length);
});
test('PID reuse',()=>denied([...core,{...ag[0],start:new Date(Date.now()+60000).toISOString()},ag[1]]));
test('session mismatch',()=>denied([...core,ag[0],{...ag[1],session:9}]));
test('native PID mismatch',()=>assert.ok(check([...core,...ag],hosts,{[o]:[22,32]}).issues.length));
test('native pair',()=>assert.deepEqual(check([...core,...ag],hosts,{[o]:[22,23]}).issues,[]));
for (const flags of ['--no-warnings --import "C:\\some path\\pre.mjs"','--import=pre.mjs','-r hook.mjs','--max-old-space-size=2048 --import p.mjs']) {
 test(flags,()=>ok([...core,ag[0],{...ag[1],cmd:ag[1].cmd.replace('node ', 'node '+flags+' ')}]));
}
test('unknown flag cannot be silently ignored',()=>denied([...core,...ag,{...cli[1],cmd:cli[1].cmd.replace('node ','node --mystery '),pid:90,parent:20}]));
test('missing CLI supervisor cannot account for desktop worker',()=>denied([...core,ag[1]]));
test('wrong exe family',()=>denied([...core,{...ag[0],parent:10},ag[1]]));

test('reject extra node supervisor argument',()=>denied([...core,{...ag[0],cmd:ag[0].cmd+' --unknown'},ag[1]]));
test('native launcher with explicit node runtime',()=>ok([...core,{...ag[0],cmd:ag[0].cmd.replace('node ','mcp-supervisor.exe ')+' "C:\\Tools\\node.exe"'},ag[1]]));
test('reject ambiguous AG workers without pin',()=>denied([...core,...ag,line(44,20,o,true),line(45,44,o)]));
test('multiple Codex tools can be paired',()=>{
 const rows=[...core,...ag,line(46,10,f,true),line(47,46,f)];
 assert.ok(check(rows).issues.length);
 assert.deepEqual(check(rows,hosts,{[f]:[46,47]}).issues,[]);
});
test('supervisor age is checked',()=>{
 const a=new Date(100).toISOString();
 const old=[...core,...ag].map(r=>({...r,start:r.pid===22?a:r.start}));
 const tree=hosts.map(r=>({...r,start:new Date(0).toISOString()}));
 assert.ok(check(old,tree).issues.includes('RELOAD_REQUIRED:mcp-supervisor'));
});
