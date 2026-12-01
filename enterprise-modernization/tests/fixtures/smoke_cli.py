#!/usr/bin/env python3
"""Synthetic CLI integration smoke. All Maven, OpenRewrite and JUnit outcomes are test doubles."""
import argparse,json,os,shutil,subprocess,sys
from pathlib import Path
p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--output',type=Path,required=True)
p.add_argument('--internal-session',action='store_true',help='Exercise default project-local init (self-contained fixture only).')
p.add_argument('--lab-root',type=Path,help='Optional legacy external Lab (must have migration-lab/prepare.py). Default is self-contained synthetic fixture.')
a=p.parse_args();
if a.internal_session and a.lab_root:p.error('--internal-session requires self-contained fixture')
out=a.output.resolve();out.mkdir(parents=True,exist_ok=False)
pack=Path(__file__).resolve().parents[2];fixture=Path(__file__).resolve().parent
mock=out/'mock-bin';mock.mkdir();shutil.copyfile(fixture/'mock_mvn.py',mock/'mvn');(mock/'mvn').chmod(0o755)
jdk=out/'fake-jdk';(jdk/'bin').mkdir(parents=True);(jdk/'bin/java').write_text('#!/bin/sh\necho \'openjdk version "17.0.0" (TEST DOUBLE)\' >&2\n');(jdk/'bin/java').chmod(0o755)
env=os.environ.copy();env['PATH']=str(mock)+os.pathsep+env['PATH'];env.pop('JAVA_HOME',None)
s=out/'run/session';trace=[]
def cmd(*args,expect=0):
    session_args=[] if a.internal_session and args[0]=='init' else ['--session',str(s)]
    r=subprocess.run([sys.executable,str(pack/'tools/modernize.py'),*session_args,*args],env=env,text=True,capture_output=True)
    trace.append({'command':args[0],'exit':r.returncode,'expected':expect});print(args[0],r.returncode,flush=True)
    if r.returncode!=expect:raise RuntimeError(r.stdout[-3000:]+'\n'+r.stderr[-3000:])
    return r.stdout

def latest(prefix):return sorted(s.glob(prefix+'-*'))[-1]
def write(p,data):p.write_text(json.dumps(data,indent=2)+'\n');return str(p)
def manifest():return json.loads((latest('tasks')/'manifest.json').read_text())
if a.lab_root:
    subprocess.run([sys.executable,str(a.lab_root.resolve()/'migration-lab/prepare.py'),'--output',str(out/'run')],check=True,env=env)
else:
    src=out/'source';src.mkdir()
    (src/'pom.xml').write_text('''<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <parent><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter-parent</artifactId><version>3.5.7</version></parent>
  <groupId>lab</groupId><artifactId>behavior-migration</artifactId><version>1.0.0</version>
  <properties><java.version>17</java.version><maven.compiler.release>17</maven.compiler.release></properties>
  <dependencies><dependency><groupId>com.fasterxml.jackson.core</groupId><artifactId>jackson-databind</artifactId></dependency></dependencies>
</project>
''')
    j=src/'src/main/java/lab/JsonCodec.java';j.parent.mkdir(parents=True);j.write_text('package lab;\nimport com.fasterxml.jackson.databind.ObjectMapper;\nclass JsonCodec { ObjectMapper mapper = new ObjectMapper(); }\n')
    j=src/'src/test/java/lab/JsonCodecContractTest.java';j.parent.mkdir(parents=True);j.write_text('// SYNTHETIC CLI fixture. Mock Maven emits fake XML; not a runtime test.\npackage lab;\nclass JsonCodecContractTest {}\n')
    subprocess.run(['git','init','-q',str(src)],check=True);subprocess.run(['git','-C',str(src),'add','.'],check=True);subprocess.run(['git','-C',str(src),'-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','-qm','synthetic source'],check=True)
    init_result=json.loads(cmd('init','--project',str(src),'--config',str(pack/'examples/java17-to-boot413.json')))
    if a.internal_session:
        s=Path(init_result['session']);assert s.parent==src/'.modernization/sessions'
cmd('capture','--side','baseline','--execute-approved-build');cmd('plan','--plugin-version','6.46.1','--recipe-artifact','org.openrewrite.recipe:rewrite-spring:6.37.1');cmd('scan','--phase','BASELINE')

def plan_contract():
    cmd('acceptance-template');c=json.loads((latest('acceptance-template')/'contract-template.json').read_text());m=manifest()
    specs={(t['task_id'],r['id']):r for t in m['tasks'] for r in t['acceptance_cases']}
    test='.|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault';file='src/test/java/lab/JsonCodecContractTest.java'
    # One representative paired mapping. Other rows exercise reviewed N/A or assessment
    # handling. All assertions, applicability and evidence in this script are synthetic.
    for r in c['acceptance']:
        if r['reason']:continue
        spec=specs[r['task_id'],r['case_id']]
        if r['case_id']=='T-JCK3-01' and (s/'baseline'/file).is_file():
            if not any(t['task_id']==r['task_id'] for t in c['tests']):c['tests'].append({'task_id':r['task_id'],'files':[file],'cases':[test]})
            r.update(disposition='TEST',reason='SYNTHETIC mapping only',tests=[test])
        else:r.update(disposition='ASSESSMENT' if spec['verification_mode']=='ASSESSMENT_ALLOWED' else 'NOT_APPLICABLE',reason='SYNTHETIC decision only',tests=[])
    for g in c.get('finding_groups',[]):
        if not g['reason']:g.update(disposition='NOT_APPLICABLE',reason='SYNTHETIC group decision only',tests=[])
    return c

c=plan_contract();assert c['acceptance'];partial={**c,'acceptance':c['acceptance'][:-1]}
cmd('freeze-tests','--contract',write(s/'contract-incomplete.json',partial));cmd('verify','--side','baseline','--java-home',str(jdk),'--execute-approved-build');cmd('dry-run','--execute-approved-build',expect=3)
cmd('freeze-tests','--contract',write(s/'contract-first.json',c));cmd('effective-java','--side','baseline','--execute-approved-build')
for _ in range(2):
    cmd('dry-run','--execute-approved-build');d=json.loads((latest('rewrite')/'preview.json').read_text());cmd('apply','--approve-patch-sha256',d['patch_sha256'])
cmd('capture','--side','target','--execute-approved-build');cmd('scan','--phase','POST_REWRITE');c=plan_contract();cmd('freeze-tests','--contract',write(s/'contract-final.json',c));cmd('verify','--side','target','--java-home',str(jdk),'--execute-approved-build');cmd('effective-java','--side','target','--execute-approved-build');cmd('response-template')
resp=json.loads((latest('responses')/'response-template.json').read_text())
for r in resp['results']:
    r.update(decision='NO_CHANGE' if r['tests'] else 'NOT_APPLICABLE',reason='SYNTHETIC CONTROL FLOW ONLY — not a real rule determination',evidence=[{'side':'baseline','path':'pom.xml'}])
    for row in r.get('finding_reviews',[]):row.update(reason='SYNTHETIC group review only',evidence=[{'side':'baseline','path':'pom.xml'}])
    for row in r['acceptance']:row.update(reason='SYNTHETIC control flow only',evidence=[{'side':'baseline','path':'pom.xml'}])
# Missing individual case must block even with all parent task responses present.
partial=json.loads(json.dumps(resp));next(r for r in partial['results'] if r['acceptance'])['acceptance'].pop()
l=json.loads(cmd('submit','--responses',write(s/'partial.json',partial)));assert l['missing_acceptance'];cmd('review','--approve-ledger-sha256',l['sha256'],expect=3);cmd('report',expect=2)
blocked=json.loads((latest('report')/'summary-report.json').read_text());assert 'ACCEPTANCE_CASES_NOT_CLOSED' in blocked['issues']
l=json.loads(cmd('submit','--responses',write(s/'full.json',resp)));cmd('review','--approve-ledger-sha256',l['sha256']);cmd('report')
final=json.loads((latest('report')/'summary-report.json').read_text());assert final['acceptance']['complete'] and final['acceptance']['counts'].get('PASS_PAIRED_TEST',0)>0
summary={'test_double_only':True,'actual_maven_openrewrite_runtime':'NOT_RUN','steps':trace,'synthetic_gate':final['gate'],'synthetic_task_count':len(final['tasks']),'synthetic_case_pairs':final['acceptance']['total_task_case_pairs'],'synthetic_case_status_counts':final['acceptance']['counts']}
write(out/'smoke-result.json',summary);print(json.dumps(summary,indent=2))
