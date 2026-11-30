#!/usr/bin/env python3
"""Run a synthetic integration smoke against the Lab; no real Maven or JVM test execution."""
import argparse,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('--lab-root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();lab=a.lab_root.resolve();out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
pack=Path(__file__).resolve().parents[2];fixture=Path(__file__).resolve().parent;mock=out/'mock-bin';mock.mkdir();shutil.copyfile(fixture/'mock_mvn.py',mock/'mvn');(mock/'mvn').chmod(0o755);jdk=out/'fake-jdk';(jdk/'bin').mkdir(parents=True);(jdk/'bin/java').write_text('#!/bin/sh\necho \'openjdk version "17.0.0" (TEST DOUBLE)\' >&2\n');(jdk/'bin/java').chmod(0o755)
env=os.environ.copy();env['PATH']=str(mock)+os.pathsep+env['PATH'];env.pop('JAVA_HOME',None)
s=out/'run/session';trace=[]
def cmd(*args,expect=0):
    r=subprocess.run([sys.executable,str(pack/'tools/modernize.py'),'--session',str(s),*args],env=env,text=True,capture_output=True);trace.append({'command':args[0],'exit':r.returncode,'expected':expect});print(args[0],r.returncode,flush=True)
    if r.returncode!=expect:raise RuntimeError(r.stdout[-2000:]+'\n'+r.stderr[-2000:])
    return r.stdout
def latest(prefix):return sorted(s.glob(prefix+'-*'))[-1]
subprocess.run([sys.executable,str(lab/'migration-lab/prepare.py'),'--output',str(out/'run')],check=True,env=env)
cmd('capture','--side','baseline','--execute-approved-build');cmd('plan','--plugin-version','6.46.1','--recipe-artifact','org.openrewrite.recipe:rewrite-spring:6.37.1');cmd('scan','--phase','BASELINE')
subprocess.run([sys.executable,str(lab/'migration-lab/propose_contract.py'),'--session',str(s),'--output',str(s/'contract-first.json')],check=True)
cmd('freeze-tests','--contract',str(s/'contract-first.json'));cmd('verify','--side','baseline','--java-home',str(jdk),'--execute-approved-build');cmd('effective-java','--side','baseline','--execute-approved-build')
for _ in range(2):
    cmd('dry-run','--execute-approved-build');d=json.loads((latest('rewrite')/'preview.json').read_text());cmd('apply','--approve-patch-sha256',d['patch_sha256'])
cmd('capture','--side','target','--execute-approved-build');cmd('scan','--phase','POST_REWRITE');cmd('verify','--side','target','--java-home',str(jdk),'--execute-approved-build');cmd('effective-java','--side','target','--execute-approved-build');cmd('response-template')
resp=json.loads((latest('responses')/'response-template.json').read_text())
for r in resp['results']:
    r.update(decision='NO_CHANGE' if r['tests'] else 'NOT_APPLICABLE',reason='SYNTHETIC CONTROL FLOW ONLY — not a real rule determination',evidence=[{'side':'baseline','path':'pom.xml'}])
# Incomplete submission must fail review. Then submit full response revision.
partial={**resp,'results':resp['results'][:-1]};(s/'partial.json').write_text(json.dumps(partial));l=json.loads(cmd('submit','--responses',str(s/'partial.json')));cmd('review','--approve-ledger-sha256',l['sha256'],expect=3);cmd('report',expect=2)
(s/'full.json').write_text(json.dumps(resp));l=json.loads(cmd('submit','--responses',str(s/'full.json')));cmd('review','--approve-ledger-sha256',l['sha256']);cmd('report')
final=json.loads((latest('report')/'summary-report.json').read_text());summary={'test_double_only':True,'actual_maven_openrewrite_runtime':'NOT_RUN','steps':trace,'synthetic_gate':final['gate'],'synthetic_task_count':len(final['tasks'])};(out/'smoke-result.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary,indent=2))
