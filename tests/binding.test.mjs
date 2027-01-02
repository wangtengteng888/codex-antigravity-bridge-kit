import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { execFileSync } from "node:child_process";
import { DatabaseSync } from "node:sqlite";
import { pathToFileURL } from "node:url";

const {captureCheckoutScope} = await import(pathToFileURL(path.join(process.env.UPSTREAM_SRC, "project-scope.mjs")));
const code = fs.readFileSync(new URL("../antigravity-bridge.mjs", import.meta.url), "utf8");
const cut = (a,b) => code.slice(code.indexOf(a),code.indexOf(b,code.indexOf(a)));
const check = Function("fs","path","captureCheckoutScope","preflightFailure",
  cut("async function checkProjectBinding", "async function identifySender") +
  cut("function directoryMissing", "\n}\n") + "\n}\nreturn checkProjectBinding")(
  fs,path,captureCheckoutScope,code => Object.assign(new Error(code),{code}));

test("stale desktop binding stops sends without altering either project",async t=>{
  const home = fs.mkdtempSync(path.join(os.tmpdir(),"binding-"));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const cwd = path.join(home,"新项目"), old = path.join(home,"旧项目");
  fs.mkdirSync(cwd);
  const ctx = {cwd,threadId:"t"};
  await check(ctx,home);
  fs.writeFileSync(path.join(home,".codex-global-state.json"),JSON.stringify({
    "thread-project-assignments":{t:{projectKind:"local",projectId:"p"}},
    "local-projects":{p:{id:"p",rootPaths:[old]}}
  }));
  await assert.rejects(check(ctx,home),{code:"PROJECT_PATH_CHANGED"});
  const db = new DatabaseSync(path.join(home,".codex-global-state.sqlite"));
  db.exec("CREATE TABLE settings(scope,key PRIMARY KEY,value)");
  const put = (key,obj)=>db.prepare("INSERT OR REPLACE INTO settings VALUES ('global',?,?)").run(key,JSON.stringify(obj));
  put("local-projects",{p:{id:"p",rootPaths:[cwd]}});
  put("thread-project-assignments",{t:{projectKind:"local",projectId:"p"}});
  db.close();
  await check(ctx,home);
  const hist = new DatabaseSync(path.join(home,"state_5.sqlite"));
  hist.exec("CREATE TABLE threads(id,cwd)");
  hist.prepare("INSERT INTO threads VALUES('t',?)").run("\\\\?\\"+old);
  hist.close();
  const changed = {code:"PROJECT_PATH_CHANGED"};
  await assert.rejects(check({...ctx,cwd:null},home),changed);
  assert(!fs.existsSync(old));
  fs.mkdirSync(old);
  await assert.rejects(check({...ctx,cwd:old},home),changed);
  await check({...ctx,threadId:"unassigned"},home);
  const git = (...args)=>execFileSync("git",["-C",cwd,...args],{stdio:"pipe"});
  git("init","-q");
  git("-c","user.name=fixture","-c","user.email=fixture@example.invalid","commit","--allow-empty","-m","test");
  const other = path.join(home,"registered");
  git("worktree","add","--detach",other);
  await check({...ctx,cwd:other},home);
  const update = new DatabaseSync(path.join(home,".codex-global-state.sqlite"));
  update.prepare("UPDATE settings SET value=? WHERE key='local-projects'").run(JSON.stringify({p:{id:"p",rootPaths:[old,cwd]}}));
  update.close();
  await check(ctx,home);
  assert.deepEqual(fs.readdirSync(old),[]);
});
