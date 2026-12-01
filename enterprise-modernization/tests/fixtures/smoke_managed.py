#!/usr/bin/env python3
"""Synthetic managed CLI smoke: mock Maven and synthetic Agent responses, NOT runtime evidence."""
import json,os,shutil,subprocess,sys,tempfile
from pathlib import Path
pack=Path(__file__).resolve().parents[2]
deferred='--defer-baseline' in sys.argv[2:]
hybrid='--missing-41' in sys.argv[2:] or '--missing-41-unfixed' in sys.argv[2:]
hybrid_unfixed='--missing-41-unfixed' in sys.argv[2:]
maria='--mariadb-policy' in sys.argv[2:] or '--mariadb-policy-unfixed' in sys.argv[2:]
unfixed='--mariadb-policy-unfixed' in sys.argv[2:]
out=Path(sys.argv[1]).resolve();out.mkdir();src=out/'source';src.mkdir();mock=out/'bin';mock.mkdir();shutil.copyfile(Path(__file__).with_name('mock_mvn.py'),mock/'mvn');(mock/'mvn').chmod(0o755)
if deferred:
    with (mock/'mvn').open('a') as stream:stream.write("\nif version.startswith('3.') and 'verify' in args:raise SystemExit(1)\n")
jdk=out/'jdk';(jdk/'bin').mkdir(parents=True);(jdk/'bin/java').write_text('#!/bin/sh\necho \'openjdk version "17.0.0" (TEST DOUBLE)\' >&2\n');(jdk/'bin/java').chmod(0o755)
env={**os.environ,'PATH':str(mock)+os.pathsep+os.environ['PATH']};env.pop('JAVA_HOME',None)
if hybrid:env['MOCK_MISSING_41']='1'
(src/'pom.xml').write_text('''<project xmlns="http://maven.apache.org/POM/4.0.0">
<modelVersion>4.0.0</modelVersion>
<parent><groupId>org.springframework.boot</groupId><artifactId>spring-boot-starter-parent</artifactId><version>3.5.7</version></parent>
<groupId>lab</groupId><artifactId>behavior-migration</artifactId><version>1.0.0</version>
<properties><java.version>17</java.version><maven.compiler.release>17</maven.compiler.release></properties>
<dependencies><dependency><groupId>com.fasterxml.jackson.core</groupId><artifactId>jackson-databind</artifactId></dependency></dependencies></project>\n''')
if maria:
    p=src/'pom.xml';p.write_text(p.read_text().replace('</dependencies>','<dependency><groupId>org.mariadb.jdbc</groupId><artifactId>mariadb-java-client</artifactId><scope>runtime</scope></dependency></dependencies>'))
f='src/test/java/lab/JsonCodecContractTest.java';p=src/f;p.parent.mkdir(parents=True);p.write_text('package lab; class JsonCodecContractTest {}\n')
p=src/'src/main/java/lab/JsonCodec.java';p.parent.mkdir(parents=True);p.write_text('package lab;\nimport com.fasterxml.jackson.databind.ObjectMapper;\nclass JsonCodec { ObjectMapper mapper = new ObjectMapper(); }\n')
for args in [('init','-q'),('add','.'),('-c','user.name=Fixture','-c','user.email=fixture@local.invalid','commit','-qm','fixture')]:subprocess.run(['git','-C',str(src),*args],check=True)
s=None;trace=[]
def cmd(*args,expect=0):
    r=subprocess.run([sys.executable,str(pack/'tools/modernize.py'),*(['--session',str(s)] if s else []),*map(str,args)],env=env,capture_output=True,text=True)
    trace.append({'cmd':args[0],'exit':r.returncode});print(args[0],r.returncode,flush=True)
    assert r.returncode==expect,(r.stdout[-3000:],r.stderr[-3000:])
    return json.loads(r.stdout) if expect==0 else None
r=cmd('start','--project',src,'--config',pack/'examples/java17-to-boot413.json','--plugin-version','6.46.1','--recipe-artifact','org.openrewrite.recipe:rewrite-spring:6.37.1','--baseline-java',jdk,'--target-java',jdk,'--rewrite-java',jdk,'--policy','flexible' if deferred else 'balanced');s=Path(r['session'])
cmd('scan','--phase','BASELINE',expect=3)
r=cmd('next');assert r['pending']['detail']['type']=='BUILD';cmd('approve','--action',r['pending']['id'],'--decision','approve','--reason','SYNTHETIC authorization')
for i in range(12):
    r=cmd('next');print(r['step'],r['pending']['kind'] if r['pending'] else None,flush=True)
    if r['step']=='COMPLETE':break
    p=r['pending'];assert p,p
    if p['kind']=='AGENT':
        c=json.loads(Path(p['detail']['template']).read_text());m=json.loads(Path(p['detail']['manifest']).read_text())
        if p['detail']['type']=='CONTRACT':
            if hybrid:
                assert any(t['rule_id']=='SYSTEM-AGENT-RECIPE-STAGE' for t in m['tasks'])
                assert p['detail']['agent_recipe_stages'][0]['method']=='AGENT_RULES'
                if r['step']=='REMEDIATION':
                    pom=s/'target/pom.xml';assert '<version>4.0.9</version>' in pom.read_text()
                    if not hybrid_unfixed:pom.write_text(pom.read_text().replace('<version>4.0.9</version>','<version>4.1.3</version>',1))
            if maria:
                assert any(t['rule_id']=='SYSTEM-MARIADB-JDBC-SECURITY' for t in m['tasks'])
                if r['step']=='REMEDIATION' and not unfixed:
                    pom=s/'target/pom.xml';pom.write_text(pom.read_text().replace('</properties>','<mariadb.version>3.5.11</mariadb.version></properties>'))
            specs={(t['task_id'],a['id']):a for t in m['tasks'] for a in t['acceptance_cases']}
            test='.|lab.JsonCodecContractTest|explicitNullPreservesLegacyDefault'
            for row in c['acceptance']:
                if row['reason']:continue
                spec=specs[row['task_id'],row['case_id']]
                if row['case_id']=='T-JCK3-01':
                    if not any(t['task_id']==row['task_id'] for t in c['tests']):c['tests'].append({'task_id':row['task_id'],'files':[f],'cases':[test]})
                    row.update(disposition='TEST',reason='SYNTHETIC test mapping',tests=[test])
                else:row.update(disposition='ASSESSMENT' if spec['verification_mode']=='ASSESSMENT_ALLOWED' else 'NOT_APPLICABLE',reason='SYNTHETIC decision',tests=[])
            for g in c['finding_groups']:
                if not g['reason']:g.update(disposition='NOT_APPLICABLE',reason='SYNTHETIC group decision',tests=[])
        else:
            for row in c['results']:
                row.update(decision='NO_CHANGE' if row['tests'] else 'NOT_APPLICABLE',reason='SYNTHETIC control flow only',evidence=[{'side':'baseline','path':'pom.xml'}])
                if hybrid and row['rule_id']=='SYSTEM-AGENT-RECIPE-STAGE':row.update(decision='BLOCKED' if hybrid_unfixed else 'CHANGE_NEEDED',changes=[] if hybrid_unfixed else ['pom.xml'],evidence=[{'side':'target','path':'pom.xml'}])
                for x in row['acceptance']+row['finding_reviews']:x.update(reason='SYNTHETIC control flow only',evidence=[{'side':'baseline','path':'pom.xml'}])
        file=out/f'submission-{i}.json';file.write_text(json.dumps(c));z=cmd('submit','--action',p['id'],'--file',file);assert z['pending'] is None,z
    elif p['kind']=='APPROVAL':
        z=cmd('approve','--action',p['id'],'--decision','approve','--reason','SYNTHETIC operator approval');assert z['pending'] is None,z
    elif (deferred or unfixed or hybrid_unfixed) and p['step']=='GATE' and 'finish' in p['choices']:
        cmd('approve','--action',p['id'],'--decision','finish','--reason','SYNTHETIC failed baseline remains unverified')
    else:raise AssertionError(p)
else:raise AssertionError('Loop did not finish')
r=cmd('report');assert r['verification_gate']==('BLOCKED' if deferred or unfixed or hybrid_unfixed else 'PASS_SCOPED'),r['issues'];(out/'result.json').write_text(json.dumps({'test_double_only':True,'gate':r['verification_gate'],'trace':trace},indent=2));print('SYNTHETIC '+r['verification_gate'],flush=True)
if maria:
    report=json.loads((Path(r['legacy_report'])/'summary-report.json').read_text());assert report['dependency_security']['source']['rows'][0]['version']=='3.5.9';assert report['dependency_security']['target']['rows'][0]['version']==('3.5.9' if unfixed else '3.5.11');assert ('MARIADB_JDBC_SECURITY_POLICY_VIOLATION' in report['issues'])==unfixed

if hybrid:
    report=json.loads((Path(r['legacy_report'])/'summary-report.json').read_text())
    assert [x['method'] for x in report['recipe_execution_plan']]==['OPENREWRITE','AGENT_RULES']
    assert len(report['recipe_stages'])==1 and report['recipe_stages'][0]['recipe'].endswith('4_0')
    assert 'RECIPE_STAGE_INCOMPLETE' not in report['issues']
    assert report['target_boot_versions']==(['4.0.9'] if hybrid_unfixed else ['4.1.3'])
    assert ('EXACT_TARGET_VERSION_NOT_OBSERVED' in report['issues'])==hybrid_unfixed
    assert ('AGENT_RECIPE_STAGE_UNRESOLVED' in report['issues'])==hybrid_unfixed
