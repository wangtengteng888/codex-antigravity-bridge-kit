from pathlib import Path as P
import sys,subprocess,hashlib,json,tempfile,shutil
import os
pkg=P(__file__).resolve().parents[1]
original=P(os.environ['UPSTREAM_SRC']).resolve()
def expect(call,rc,folder,backup=None,diag=False):
 cmd=[sys.executable,'-B',pkg/'install.py',call,'--install',folder]
 if diag:cmd.append('--diagnostics')
 if backup:cmd.extend(['--backup',backup])
 result=subprocess.run(cmd,capture_output=True,encoding='utf8')
 assert result.returncode==rc,(call,result.returncode,result.stderr[:90])
def main():
 names=['antigravity-bridge.mjs','antigravity-outbound-targets.mjs']
 with tempfile.TemporaryDirectory(prefix='fixture_') as tmp:
  root=P(tmp)/'fixture'
  dst=root/'node_modules/@minhspark/codex-mcp-bridge/src'
  dst.mkdir(parents=True)
  meta=dst.parent/'package.json'
  meta.write_text('{"name":"@minhspark/codex-mcp-bridge","version":"3.2.5"}',encoding='utf8')
  def contents(f):return [(f/n).read_bytes() for n in names]
  def put(items):
   for n,v in zip(names,items):(dst/n).write_bytes(v)
  old=contents(original)
  new=contents(pkg)
  ok=P(tmp)/'testbackup'
  put(old)
  expect('plan',0,root)
  expect('check',1,root)
  expect('apply',0,root,ok)
  expect('check',0,root)
  assert contents(dst)==new and contents(ok)==old
  print('PASS original/plan, apply, backup, check')
  expect('apply',0,root,P(tmp)/'again')
  assert not (P(tmp)/'again').exists() and contents(dst)==new
  print('PASS idempotent apply')
  put([b'private-customization',new[1]])
  expect('rollback',1,root,ok)
  expect('apply',1,root,P(tmp)/'private')
  assert contents(dst)[0]==b'private-customization'
  print('PASS customized files preserved')
  put(new)
  expect('rollback',0,root,ok)
  assert contents(dst)==old
  print('PASS byte-exact rollback')
  v7=P(os.environ['V7_MODULES'])
  put(contents(v7))
  before=contents(dst)
  upgrade=P(tmp)/'upgrade'
  expect('apply',0,root,upgrade)
  assert contents(dst)==new
  supervisor='mcp-supervisor.mjs'
  base_supervisor=P(os.environ.get('SUPERVISOR_BASE',os.environ['BRIDGE_SRC']))/supervisor
  shutil.copyfile(base_supervisor,dst/supervisor)
  diag=P(tmp)/'diagnostics'
  expect('apply',0,root,diag,True)
  assert (dst/supervisor).read_bytes()==(pkg/supervisor).read_bytes()
  expect('rollback',0,root,diag,True)
  assert (dst/supervisor).read_bytes()==base_supervisor.read_bytes()
  expect('rollback',0,root,upgrade)
  assert contents(dst)==before
  print('PASS V7 upgrade, optional diagnostics and two byte-exact rollbacks')
  put([old[0],new[1]])
  expect('apply',1,root,P(tmp)/'mixed')
  assert contents(dst)==[old[0],new[1]]
  print('PASS mixed versions refused')
  meta.write_text('{"name":"@minhspark/codex-mcp-bridge","version":"3.2.6"}',encoding='utf8')
  expect('plan',1,root)
  print('PASS wrong version refused')
if __name__=='__main__':main()
