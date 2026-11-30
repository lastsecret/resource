#!/usr/bin/env python3
"""C01 orchestrator. Staged CLI, explicit approvals, local evidence only."""
import argparse,sys,json,os,re
from pathlib import Path
import workflow14 as w
import acceptance_gate as ac
from resolve_evidence import acquire
from migration_scan import analyze
from decision_router import route as route_decisions
from artifact_diffs import attach
from inventory import import_tree

def latest(root,prefix):
    dirs=sorted(x for x in root.glob(prefix+'-*') if x.is_dir() and re.fullmatch(re.escape(prefix)+r'-\d{4}',x.name));return dirs[-1] if dirs else None
def next_dir(root,prefix):
    prev=latest(root,prefix);return root/(prefix+'-'+str(int(prev.name.rsplit('-',1)[-1])+1 if prev else 1).zfill(4))
def latest_json(root,prefix,name):
    p=latest(root,prefix);w.require(p and (p/name).is_file(),f'Missing {prefix}: {name}');return w.read(p/name)
def capture(root,project,side,profiles,approved):
    out=next_dir(root,'capture-'+side);out.mkdir();before=w.digest(w.snapshot(project));result=acquire(project,out,profiles,approved)
    w.require(w.digest(w.snapshot(project))==before,'Capture modified project');w.write(out/'result.json',{'snapshot':before,'profile':profiles,'result':result});w.require(result['status']=='CAPTURED_SCOPED','Graph acquisition incomplete: '+result['status']);return result['inventory_side']
def captured(root,project,side,profiles):
    data=latest_json(root,'capture-'+side,'result.json');w.require(data['snapshot']==w.digest(w.snapshot(project)) and data['profile']==profiles,'Stale dependency capture');w.require(data['result']['status']=='CAPTURED_SCOPED','Missing captured scope');return data['result']['inventory_side']
def contract(root):
    p=latest(root,'contract');return w.read(p/'contract.json') if p else {'tests':{},'protected':{}}
def manifest(root):
    m=latest_json(root,'tasks','manifest.json');w.require(m['manifest_sha256']==w.digest(m['tasks']),'Task manifest changed')
    w.require(set(ac.GLOBAL_REFS.values())<={t['rule_id'] for t in m['tasks']},'Acceptance-aware manifest required; start a fresh session')
    ac.expected(m);return m

def acceptance_preflight(root,b,t,m,c):
    br=latest_json(root,'test-baseline','test-result.json');w.require(br['status']=='PASS' and br['snapshot']==w.digest(w.snapshot(b)),'Baseline verification required before Rewrite')
    d=latest(root,'test-baseline');w.require(w.sha(d/'maven.log')==br['run']['log_sha256'] and all(w.sha(d/'junit'/k)==v for k,v in br['raw_report_sha256'].items()),'Baseline test evidence changed')
    ac.pre_rewrite(m,c,br)
    w.require(all(br['cases'].get(k)=='PASS' for v in c['tests'].values() for k in v['cases']),'Frozen tests must pass on baseline')
    bs=w.snapshot(b);ts=w.snapshot(t);w.require(all(bs.get(k)==v and ts.get(k)==v for k,v in c['protected'].items()),'Protected test changed')
    return {'manifest_sha256':m['manifest_sha256'],'contract_sha256':w.digest(c),'baseline_result_sha256':w.digest(br)}
def new_manifest(root,report,phase):
    prev=latest(root,'tasks');old=w.read(prev/'manifest.json') if prev else None
    result=w.tasks_from(report,phase,old,include_global=True);out=next_dir(root,'tasks');out.mkdir();w.write(out/'manifest.json',result)
    # Work list grouped by Rule ID; independent records required even when sharing remediation.
    lines=['# Rule task manifest','',f"Manifest: `{result['manifest_sha256']}`",'','| Rule ID | Task ID | Level | Module | Location |','|---|---|---|---|---|']
    for t in result['tasks']:lines.append('| '+' | '.join(str(t.get(k) or 'UNRESOLVED').replace('|','\\|') for k in ('rule_id','task_id','level','module','location'))+' |')
    lines.extend(['','## Acceptance specifications by rule','', 'Evaluate every task/case pair; see manifest.json for complete scenarios.',''])
    for rid in sorted({t['rule_id'] for t in result['tasks']}):
        cases=ac.specs(rid)
        lines.append('- '+rid+': '+(', '.join(c['id'] for c in cases) or 'NO_CASE_SPEC — retain original rule verification policy'))
    (out/'TASKS.md').write_text('\n'.join(lines)+'\n',encoding='utf8');return result

def scan(root,session,base,target,phase,source_graph,target_graph=None):
    graph={'source':source_graph,'target':target_graph} if target_graph else None
    project=base if phase=='BASELINE' else target
    source_cp=w.read(latest(root,'capture-baseline')/'merged/classpath.json')
    target_cp=w.read(latest(root,'capture-target')/'merged/classpath.json') if phase=='POST_REWRITE' else None
    # Resolve source hits against actual target versions after Rewrite as well as scanning target.
    if phase=='POST_REWRITE':
        paired=analyze(base,session['config'],graph,ast=True,attribute=bool(source_cp),classpaths=source_cp)
        w.require(paired['route']['status']=='CANDIDATES_SELECTED','Unsupported scanner route')
        attach(paired,base,source_cp,target_cp);route_decisions(paired,base,target)
        new_manifest(root,paired,'BASELINE_PAIRED_ACTUAL_TARGET')
    cp=source_cp if phase=='BASELINE' else target_cp
    report=analyze(project,session['config'],graph,ast=True,attribute=bool(cp),classpaths=cp)
    w.require(report['route']['status']=='CANDIDATES_SELECTED','Unsupported scanner route')
    if phase=='BASELINE':attach(report,project,source_cp,None)
    else:attach(report,project,None,None) # paired baseline already owns API / metadata diff
    route_decisions(report,base,target)
    if phase=='POST_REWRITE' and w.boot_versions(target_graph)!=[session['config']['target']['spring_boot_version']]:
        report['workflow_findings']=[{'rule_id':'SYSTEM-TARGET-VERSION','key':'boot-exact-target','observed':w.boot_versions(target_graph),'required':session['config']['target']['spring_boot_version']}]
    out=next_dir(root,'scan');out.mkdir();w.write(out/'report.json',report)
    if phase=='POST_REWRITE':w.write(out/'paired-baseline.json',paired)
    w.write(out/'meta.json',{'phase':phase,'target_snapshot':w.digest(w.snapshot(target)),'baseline_snapshot':w.digest(w.snapshot(base)),'graph_identity':w.graph_identity(target_graph) if target_graph else None})
    tasks=new_manifest(root,report,phase);return {'tasks':len(tasks['tasks']),'manifest_sha256':tasks['manifest_sha256'],'scan':str(out)}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path,required=True);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('init');a.add_argument('--project',required=True,type=Path);a.add_argument('--config',required=True,type=Path);a.add_argument('--source-profiles');a.add_argument('--target-profiles')
    for name in ('capture','scan','freeze-tests','dry-run','verify','effective-java'):
        a=sub.add_parser(name)
        if name in ('capture','verify','effective-java'):a.add_argument('--side',choices=['baseline','target'],required=True)
        if name in ('capture','dry-run','verify','effective-java'):a.add_argument('--execute-approved-build',action='store_true')
        if name in ('dry-run','verify','effective-java'):a.add_argument('--java-home')
        if name=='scan':a.add_argument('--phase',choices=['BASELINE','POST_REWRITE'],required=True);a.add_argument('--planned-target-tree',type=Path)
        if name=='freeze-tests':a.add_argument('--contract',required=True,type=Path)
    a=sub.add_parser('plan');a.add_argument('--plugin-version',required=True);a.add_argument('--recipe-artifact',action='append',required=True);a.add_argument('--extra-recipe',action='append',default=[])
    a=sub.add_parser('apply');a.add_argument('--approve-patch-sha256',required=True);a.add_argument('--approve-jackson-patch-sha256');a.add_argument('--jackson-exception-reason')
    a=sub.add_parser('submit');a.add_argument('--responses',required=True,type=Path)
    a=sub.add_parser('review');a.add_argument('--approve-ledger-sha256',required=True)
    a=sub.add_parser('report');a.add_argument('--approve-jackson-target-sha256');a.add_argument('--jackson-exception-reason');sub.add_parser('jackson-policy');sub.add_parser('response-template');sub.add_parser('acceptance-template')
    a=p.parse_args();root=a.session.resolve()
    try:
        if a.cmd=='init':
            result=w.init(a.project,root,a.config);w.write(root/'profiles.json',{'baseline':a.source_profiles,'target':a.target_profiles});print(json.dumps(result,indent=2));return 0
        s=w.read(root/'session.json');profiles=w.read(root/'profiles.json');b=root/'baseline';t=root/'target';cfg=s['config'];expected=s['resolved_target_java'];c=contract(root)
        planfile=root/'recipe-plan.json';result=None
        if a.cmd=='capture':
            project=b if a.side=='baseline' else t;result=capture(root,project,a.side,profiles[a.side],a.execute_approved_build)
            result={'status':'CAPTURED_SCOPED','module_count':len(result['module_coordinates']),'boot_versions':w.boot_versions(result)}
        elif a.cmd=='plan':
            sg=captured(root,b,'baseline',profiles['baseline']);plan=w.recipe_plan(cfg,sg,a.plugin_version,a.recipe_artifact,a.extra_recipe);w.write(planfile,plan);result=plan
        elif a.cmd=='scan':
            sg=captured(root,b,'baseline',profiles['baseline']);tg=None
            if a.phase=='POST_REWRITE':
                w.require(not a.planned_target_tree,'Actual target required');tg=captured(root,t,'target',profiles['target'])
            elif a.planned_target_tree:tg=import_tree(a.planned_target_tree)
            result=scan(root,s,b,t,a.phase,sg,tg)
        elif a.cmd=='acceptance-template':
            m=manifest(root);out=next_dir(root,'acceptance-template');out.mkdir();result={'tests':[{'task_id':tid,**v} for tid,v in c['tests'].items()],'acceptance':ac.template(m,c)};w.write(out/'contract-template.json',result);result={'file':str(out/'contract-template.json'),'count':len(result['acceptance'])}
        elif a.cmd=='freeze-tests':
            m=manifest(root);result=w.freeze_contract(b,t,s['original'],m,w.read(a.contract),c if latest(root,'contract') else None);out=next_dir(root,'contract');out.mkdir();w.write(out/'contract.json',result)
        elif a.cmd=='dry-run':
            plan=w.read(planfile);m=manifest(root);w.require(latest(root,'contract'),'Freeze a test contract before Rewrite (even empty, missing tests remain blocked)')
            proof=acceptance_preflight(root,b,t,m,c)
            # All previously planned stages must be approved before advancing. Failed preview can be retried using new attempt directory.
            dirs=sorted(root.glob('rewrite-*'));applied=[d for d in dirs if (d/'applied.json').is_file()];idx=len(applied)
            w.require(idx<len(plan['stages']),'All stages processed');w.require(not dirs or (dirs[-1]/'applied.json').is_file() or not (dirs[-1]/'preview.json').is_file(),'Approve existing preview first')
            preview=next_dir(root,'rewrite');result=w.dry_run(t,plan,idx,preview,a.execute_approved_build,profiles['target'],a.java_home);w.write(preview/'acceptance-preflight.json',proof)
        elif a.cmd=='apply':
            plan=w.read(planfile);d=latest(root,'rewrite');w.require(d,'No preview');w.require(w.read(d/'acceptance-preflight.json')==acceptance_preflight(root,b,t,manifest(root),c),'Acceptance plan or baseline evidence changed after preview');result=w.apply_preview(t,plan,d,a.approve_patch_sha256,c['protected'],cfg['target']['java']['mode']=='explicit' and cfg['target']['java']['change_approved'],a.approve_jackson_patch_sha256,a.jackson_exception_reason)
        elif a.cmd=='jackson-policy':
            result=w.jackson_policy(b,t)
        elif a.cmd=='verify':
            project=b if a.side=='baseline' else t;jdk=cfg['source']['java']['feature_version'] if a.side=='baseline' else expected
            w.require(w.observed_java(a.java_home,jdk),'Run verification with actual requested JDK (use --java-home)')
            result=w.test_run(project,next_dir(root,'test-'+a.side),a.execute_approved_build,profiles[a.side],a.java_home,c['protected'])
        elif a.cmd=='effective-java':
            project=b if a.side=='baseline' else t;jdk=cfg['source']['java']['feature_version'] if a.side=='baseline' else expected
            out=next_dir(root,'java-'+a.side);result=w.effective_java(project,out,a.execute_approved_build,profiles[a.side],a.java_home,jdk)
            w.write(out/'meta.json',{'snapshot':w.digest(w.snapshot(project))})
        elif a.cmd=='response-template':
            m=manifest(root);out=next_dir(root,'responses');out.mkdir();result={'manifest_sha256':m['manifest_sha256'],'target_snapshot':w.digest(w.snapshot(t)),'results':[{'task_id':x['task_id'],'rule_id':x['rule_id'],'decision':'VALIDATION_REQUIRED','reason':'','changes':[],'evidence':[],'tests':c['tests'].get(x['task_id'],{}).get('cases',[]),'acceptance':ac.response_template(x,c)} for x in m['tasks']]};w.write(out/'response-template.json',result);result={'file':str(out/'response-template.json'),'count':len(m['tasks'])}
        elif a.cmd=='submit':
            m=manifest(root);resp=w.read(a.responses);result=w.review_responses(m,resp,b,t,w.digest(w.snapshot(t)),c,root);out=next_dir(root,'ledger');out.mkdir();w.write(out/'ledger.json',result);result={'ledger':str(out/'ledger.json'),'sha256':w.sha(out/'ledger.json'),'missing':result['missing'],'missing_acceptance':result['missing_acceptance'],'status':result['status']}
        elif a.cmd=='review':
            d=latest(root,'ledger');w.require(d,'No submitted ledger');p=d/'ledger.json';l=w.read(p);w.require(w.sha(p)==a.approve_ledger_sha256 and l['manifest_sha256']==manifest(root)['manifest_sha256'] and l['target_snapshot']==w.digest(w.snapshot(t)),'Stale or invalid ledger approval');w.require(l['baseline_snapshot']==w.digest(w.snapshot(b)) and l['contract_sha256']==w.digest(c),'Baseline or test contract changed');w.require(not l['missing'],'Missing task responses');w.require(all({r['case_id'] for r in l['responses'][tid].get('acceptance',[])}=={cid for task_id,cid in ac.expected(manifest(root)) if task_id==tid} for tid in l['responses']),'Missing acceptance responses');w.write(d/'approval.json',{'ledger_sha256':w.sha(p),'approval':'OPERATOR_REVIEWED_ALL_RESPONSES'});result={'status':'REVIEWED_NOT_VERIFIED'}
        elif a.cmd=='report':
            m=manifest(root);plan=w.read(planfile);sg=captured(root,b,'baseline',profiles['baseline']);tg=captured(root,t,'target',profiles['target']);ld=latest(root,'ledger');l=w.read(ld/'ledger.json') if ld else {};ok=bool(ld and (ld/'approval.json').is_file() and w.read(ld/'approval.json')['ledger_sha256']==w.sha(ld/'ledger.json'))
            br=latest_json(root,'test-baseline','test-result.json');tr=latest_json(root,'test-target','test-result.json');curr=w.digest(w.snapshot(t));bcurr=w.digest(w.snapshot(b));stages=[w.read(x/'applied.json') for x in sorted(root.glob('rewrite-*')) if (x/'applied.json').is_file()]
            
            for d0,rec in [(latest(root,'test-baseline'),br),(latest(root,'test-target'),tr)]:
                w.require(w.sha(d0/'maven.log')==rec['run']['log_sha256'] and all(w.sha(d0/'junit'/k)==v for k,v in rec['raw_report_sha256'].items()),'Test evidence changed')
            j=latest(root,'java-target');jb=latest(root,'java-baseline');java_ok=bool(j and jb and w.read(j/'meta.json')['snapshot']==curr and w.read(jb/'meta.json')['snapshot']==bcurr and w.read(j/'effective-java.json')['pass'] and w.read(jb/'effective-java.json')['pass'])
            meta=latest_json(root,'scan','meta.json');rep=latest_json(root,'scan','report.json');w.require(meta['phase']=='POST_REWRITE' and meta['target_snapshot']==curr and meta['baseline_snapshot']==bcurr and meta['graph_identity']==w.graph_identity(tg),'Final post-rewrite scan required on current source/target')
            w.require(all(w.snapshot(t).get(k)==v and w.snapshot(b).get(k)==v for k,v in c['protected'].items()),'Protected tests changed')
            for response in l.get('responses',{}).values():
                for case in response.get('acceptance',[]):
                    for ref in case['evidence']:
                        refs=w.resolve_response_refs([ref],b,t,root);w.require(refs[0]['sha256']==ref['sha256'],'Acceptance evidence changed')
            result=w.quality(m,l,ok,c,br,tr,sg,tg,plan,stages,curr,bcurr,java_ok,rep['preflight']['status']=='BLOCK',w.jackson_policy(b,t),a.approve_jackson_target_sha256,a.jackson_exception_reason);result.update(recipe_stages=stages,source_boot_versions=w.boot_versions(sg),target_boot_versions=w.boot_versions(tg),baseline_test=br,target_test=tr,protected_tests=c['protected'],dependency_diff=rep.get('dependency_diff'),coverage_gaps=rep.get('knowledge_coverage_gaps',[]));out=next_dir(root,'report');out.mkdir();w.write(out/'summary-report.json',result)
            lines=['# Enterprise Modernization v0.14.3 — Summary',f"Gate: **{result['gate']}**",'','Issues: '+', '.join(result['issues']),'','Jackson compatibility candidates requiring separate approval: '+str(len(result['jackson_compatibility']['findings'])),'Jackson exception approved: '+str(bool(result['jackson_compatibility_exception'])),'','| Rule | Task | Status | Decision | Reason |','|---|---|---|---|---|']
            for row in result['tasks']:
                x=row['response'] or {};lines.append('| '+' | '.join(str(k).replace('|','\\|').replace('\n',' ') for k in (row['rule_id'],row['task_id'],row['status'],x.get('decision',''),x.get('reason','')))+' |')
            lines.extend(['','## Knowledge Acceptance Cases','', 'Task/case pairs: '+str(result['acceptance']['total_task_case_pairs']), 'Closed pairs: '+str(result['acceptance']['closed']), 'Status counts: '+str(result['acceptance']['counts']), 'Pair closure rate: '+str(result['acceptance']['closure_rate_percent'])+'%', 'Distinct case IDs: '+str(result['acceptance']['distinct_case_ids']), 'Rules without case specifications: '+', '.join(result['acceptance']['rules_without_cases']),'','| Rule | Task | Case | Status | Mapped tests |','|---|---|---|---|---|'])
            for row in result['acceptance']['cases']:
                lines.append('| '+' | '.join(str(k).replace('|','\\|').replace('\n',' ') for k in (row['rule_id'],row['task_id'],row['case_id'],row['status'],', '.join((row['plan'] or {}).get('tests',[]))))+' |')
            (out/'summary-report.md').write_text('\n'.join(lines)+'\n',encoding='utf8');print(str(out));print(json.dumps({'gate':result['gate'],'issues':result['issues'],'counts':result['counts']}));return 0 if result['gate']=='PASS_SCOPED' else 2
        print(json.dumps(result,ensure_ascii=False,indent=2));return 2 if (a.cmd=='verify' and result['status']!='PASS') or (a.cmd=='effective-java' and not result['pass']) else 0
    except (ValueError,KeyError,OSError,IndexError,TypeError,RuntimeError) as e:
        if a.cmd=='report' and (root/'session.json').is_file():
            try:
                m=manifest(root) if latest(root,'tasks') else {'tasks':[]};out=next_dir(root,'report');out.mkdir();result={'gate':'BLOCKED','issues':['EVIDENCE_INCOMPLETE'],'detail':str(e),'tasks':[{**t,'status':'UNVERIFIED'} for t in m['tasks']]};w.write(out/'summary-report.json',result);(out/'summary-report.md').write_text('# Migration blocked\n\n'+str(e)+'\n\nSee summary-report.json for unverified tasks.\n');print(str(out))
            except Exception:pass
        print('BLOCKED: '+str(e),file=sys.stderr);return 3
if __name__=='__main__':raise SystemExit(main())
