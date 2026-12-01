#!/usr/bin/env python3
"""C01 orchestrator. Staged CLI, explicit approvals, local evidence only."""
import argparse,sys,json,os,re
from pathlib import Path
import workflow14 as w
import acceptance_gate as ac
import task_scope as ts
import dependency_security as ds
from maven_exec import MODES, mode_args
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
def capture(root,project,side,profiles,approved,maven_mode="online"):
    out=next_dir(root,'capture-'+side);out.mkdir();before=w.digest(w.snapshot(project));result=acquire(project,out,profiles,approved,maven_mode)
    w.require(w.digest(w.snapshot(project))==before,'Capture modified project');w.write(out/'result.json',{'snapshot':before,'profile':profiles,'maven_mode':maven_mode,'result':result});w.require(result['status']=='CAPTURED_SCOPED','Graph acquisition incomplete: '+result['status']);return result['inventory_side']
def captured(root,project,side,profiles):
    data=latest_json(root,'capture-'+side,'result.json');w.require(data['snapshot']==w.digest(w.snapshot(project)) and data['profile']==profiles,'Stale dependency capture');w.require(data.get('maven_mode','offline')==w.read(root/'session.json').get('maven_mode','offline'),'Maven mode changed; create a fresh session');w.require(data['result']['status']=='CAPTURED_SCOPED','Missing captured scope');return data['result']['inventory_side']
def contract(root):
    p=latest(root,'contract');return w.read(p/'contract.json') if p else {'tests':{},'protected':{}}
def manifest(root):
    m=latest_json(root,'tasks','manifest.json');w.require(m['manifest_sha256']==w.digest(m['tasks']),'Task manifest changed')
    w.require(set(ac.GLOBAL_REFS.values())<={t['rule_id'] for t in m['tasks']},'Acceptance-aware manifest required; start a fresh session')
    w.require(m.get('task_model')==ts.MODEL,'Old task model; create a fresh session')
    ac.expected(m);return m

def acceptance_preflight(root,b,t,m,c,defer=False):
    if defer:
        # Only execution readiness can be deferred. No integrity check is optional.
        original=w.read(root/'session.json')['original'];bs=w.snapshot(b);target_snap=w.snapshot(t)
        w.require({k:v for k,v in bs.items() if not w.is_test(k)}=={k:v for k,v in original.items() if not w.is_test(k)},'Baseline production files changed')
        w.require(all(bs.get(k)==v and target_snap.get(k)==v for k,v in c['protected'].items()),'Protected test changed')
        ac.freeze(m,c.get('acceptance',[]),c['tests'],None)
        ts.validate(m,c.get('finding_groups',[]),c['tests'])
        d=latest(root,'test-baseline');br=None
        if d and (d/'test-result.json').is_file():
            br=w.read(d/'test-result.json')
            w.require(w.sha(d/'maven.log')==br['run']['log_sha256'] and all(w.sha(d/'junit'/k)==v for k,v in br['raw_report_sha256'].items()),'Baseline test evidence changed')
        return {'manifest_sha256':m['manifest_sha256'],'contract_sha256':w.digest(c),'baseline_result_sha256':w.digest(br),'baseline_snapshot':w.digest(bs),'readiness':'DEFERRED_NOT_VERIFIED'}
    br=latest_json(root,'test-baseline','test-result.json');w.require(br['status']=='PASS' and br['snapshot']==w.digest(w.snapshot(b)),'Baseline verification required before Rewrite')
    d=latest(root,'test-baseline');w.require(w.sha(d/'maven.log')==br['run']['log_sha256'] and all(w.sha(d/'junit'/k)==v for k,v in br['raw_report_sha256'].items()),'Baseline test evidence changed')
    ac.pre_rewrite(m,c,br)
    ts.validate(m,c.get('finding_groups',[]),c['tests'],True)
    w.require(all(br['cases'].get(k)=='PASS' for v in c['tests'].values() for k in v['cases']),'Frozen tests must pass on baseline')
    bs=w.snapshot(b);target_snap=w.snapshot(t);w.require(all(bs.get(k)==v and target_snap.get(k)==v for k,v in c['protected'].items()),'Protected test changed')
    return {'manifest_sha256':m['manifest_sha256'],'contract_sha256':w.digest(c),'baseline_result_sha256':w.digest(br)}
def new_manifest(root,report,phase):
    prev=latest(root,'tasks');old=w.read(prev/'manifest.json') if prev else None
    result=w.tasks_from(report,phase,old,include_global=True);out=next_dir(root,'tasks');out.mkdir();w.write(out/'manifest.json',result)
    # Work packages group rule/module; every observation is preserved in the manifest.
    lines=['# Rule task manifest','',f"Manifest: `{result['manifest_sha256']}`",f"Stats: {result['stats']}",'','| Rule ID | Task ID | Level | Module | Kind | Locations |','|---|---|---|---|---|---|']
    for t in result['tasks']:
        display={**t,'module':t.get('module') or ('UNBOUND: '+t['unbound_module_dir'] if t.get('unbound_module_dir') else 'UNRESOLVED')}
        lines.append('| '+' | '.join(str(display.get(k) or 'UNRESOLVED').replace('|','\\|') for k in ('rule_id','task_id','level','module','work_kind'))+' | '+str(len(t['locations']))+' |')
    lines.extend(['','Inspect every observation and finding_id in manifest.json. Group only proven shared contexts; split distinct contexts using finding_groups in the contract. REVIEW_ONLY is not an automatic exclusion.'])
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
        paired=analyze(base,session['config'],graph,ast=True,attribute=bool(source_cp),classpaths=source_cp,max_hits_per_rule=None)
        w.require(paired['route']['status']=='CANDIDATES_SELECTED','Unsupported scanner route')
        attach(paired,base,source_cp,target_cp);route_decisions(paired,base,target)
        ds.attach(paired,source_graph,target_graph)
        new_manifest(root,paired,'BASELINE_PAIRED_ACTUAL_TARGET')
    cp=source_cp if phase=='BASELINE' else target_cp
    report=analyze(project,session['config'],graph,ast=True,attribute=bool(cp),classpaths=cp,max_hits_per_rule=None)
    w.require(report['route']['status']=='CANDIDATES_SELECTED','Unsupported scanner route')
    if phase=='BASELINE':attach(report,project,source_cp,None)
    else:attach(report,project,None,None) # paired baseline already owns API / metadata diff
    route_decisions(report,base,target)
    if phase=='POST_REWRITE' and w.boot_versions(target_graph)!=[session['config']['target']['spring_boot_version']]:
        report.setdefault('workflow_findings',[]).append({'rule_id':'SYSTEM-TARGET-VERSION','key':'boot-exact-target','observed':w.boot_versions(target_graph),'required':session['config']['target']['spring_boot_version']})
    ds.attach(report,source_graph,target_graph)
    planfile=root/'recipe-plan.json'
    if planfile.is_file():report.setdefault('workflow_findings',[]).extend(w.stage_findings(w.read(planfile)))
    out=next_dir(root,'scan');out.mkdir();w.write(out/'report.json',report)
    if phase=='POST_REWRITE':w.write(out/'paired-baseline.json',paired)
    w.write(out/'meta.json',{'phase':phase,'target_snapshot':w.digest(w.snapshot(target)),'baseline_snapshot':w.digest(w.snapshot(base)),'graph_identity':w.graph_identity(target_graph) if target_graph else None})
    tasks=new_manifest(root,report,phase);return {'tasks':len(tasks['tasks']),'task_stats':tasks['stats'],'manifest_sha256':tasks['manifest_sha256'],'scan':str(out)}

def main(argv=None,managed=False,defer=False,dirty=False):
    argv=list(sys.argv[1:] if argv is None else argv)
    # Managed commands share the canonical CLI, but legacy commands cannot mutate a managed session.
    if not managed:
        from workflow15 import is_managed_command, cli
        if is_managed_command(argv):return cli(argv)
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path,help='Existing session for staged commands; omit on init for automatic project-local session');sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('init');a.add_argument('--project',required=True,type=Path);a.add_argument('--config',required=True,type=Path);a.add_argument('--source-profiles');a.add_argument('--target-profiles');a.add_argument('--maven-mode',choices=MODES,default='online')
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
    a=p.parse_args(argv);root=a.session if a.cmd=='init' else a.session.resolve() if a.session else None
    if a.cmd!='init' and root is None:p.error('--session is required except for init; use the exact session path returned by init')
    try:
        if a.cmd=='init':
            result=w.init(a.project,root,a.config,a.maven_mode,allow_dirty=dirty);root=Path(result['session']);w.write(root/'profiles.json',{'baseline':a.source_profiles,'target':a.target_profiles});print(json.dumps(result,indent=2));return 0
        w.require(managed or not (root/'workflow-state.json').exists(),'Managed session: use next/status/submit/approve/resume; direct staged commands disabled');s=w.read(root/'session.json');w.require(s.get('task_model')==ts.MODEL,'Old task model; create a fresh session');profiles=w.read(root/'profiles.json');b=root/'baseline';t=root/'target';cfg=s['config'];maven_mode=s.get('maven_mode','offline');mode_args(maven_mode);expected=s['resolved_target_java'];c=contract(root)
        planfile=root/'recipe-plan.json';result=None
        if a.cmd=='capture':
            project=b if a.side=='baseline' else t;result=capture(root,project,a.side,profiles[a.side],a.execute_approved_build,maven_mode)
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
            m=manifest(root);out=next_dir(root,'acceptance-template');out.mkdir();result={'tests':[{'task_id':tid,**v} for tid,v in c['tests'].items()],'acceptance':ac.template(m,c),'finding_groups':ts.template(m,c)};w.write(out/'contract-template.json',result);result={'file':str(out/'contract-template.json'),'count':len(result['acceptance']),'finding_groups':len(result['finding_groups'])}
        elif a.cmd=='freeze-tests':
            m=manifest(root);result=w.freeze_contract(b,t,s['original'],m,w.read(a.contract),c if latest(root,'contract') else None);out=next_dir(root,'contract');out.mkdir();w.write(out/'contract.json',result)
        elif a.cmd=='dry-run':
            plan=w.read(planfile);m=manifest(root);w.require(latest(root,'contract'),'Freeze a test contract before Rewrite (even empty, missing tests remain blocked)')
            proof=acceptance_preflight(root,b,t,m,c,defer)
            # All previously planned stages must be approved before advancing. Failed preview can be retried using new attempt directory.
            dirs=sorted(root.glob('rewrite-*'));applied=[d for d in dirs if (d/'applied.json').is_file()];idx=len(applied)
            w.require(idx<len(w.rewrite_stages(plan)),'All stages processed');w.require(not dirs or (dirs[-1]/'applied.json').is_file() or not (dirs[-1]/'preview.json').is_file(),'Approve existing preview first')
            preview=next_dir(root,'rewrite');result=w.dry_run(t,plan,idx,preview,a.execute_approved_build,profiles['target'],a.java_home,maven_mode);w.write(preview/'acceptance-preflight.json',proof)
        elif a.cmd=='apply':
            plan=w.read(planfile);d=latest(root,'rewrite');w.require(d,'No preview');w.require(w.read(d/'acceptance-preflight.json')==acceptance_preflight(root,b,t,manifest(root),c,defer),'Acceptance plan or baseline evidence changed after preview');result=w.apply_preview(t,plan,d,a.approve_patch_sha256,c['protected'],cfg['target']['java']['mode']=='explicit' and cfg['target']['java']['change_approved'],a.approve_jackson_patch_sha256,a.jackson_exception_reason)
        elif a.cmd=='jackson-policy':
            result=w.jackson_policy(b,t)
        elif a.cmd=='verify':
            project=b if a.side=='baseline' else t;jdk=cfg['source']['java']['feature_version'] if a.side=='baseline' else expected
            w.require(w.observed_java(a.java_home,jdk),'Run verification with actual requested JDK (use --java-home)')
            result=w.test_run(project,next_dir(root,'test-'+a.side),a.execute_approved_build,profiles[a.side],a.java_home,c['protected'],maven_mode)
        elif a.cmd=='effective-java':
            project=b if a.side=='baseline' else t;jdk=cfg['source']['java']['feature_version'] if a.side=='baseline' else expected
            out=next_dir(root,'java-'+a.side);result=w.effective_java(project,out,a.execute_approved_build,profiles[a.side],a.java_home,jdk,maven_mode)
            w.write(out/'meta.json',{'snapshot':w.digest(w.snapshot(project))})
        elif a.cmd=='response-template':
            m=manifest(root);out=next_dir(root,'responses');out.mkdir();result={'manifest_sha256':m['manifest_sha256'],'target_snapshot':w.digest(w.snapshot(t)),'results':[{'task_id':x['task_id'],'rule_id':x['rule_id'],'decision':'VALIDATION_REQUIRED','reason':'','changes':[],'evidence':[],'tests':c['tests'].get(x['task_id'],{}).get('cases',[]),'acceptance':ac.response_template(x,c),'finding_reviews':ts.response_template(x,c)} for x in m['tasks']]};w.write(out/'response-template.json',result);result={'file':str(out/'response-template.json'),'count':len(m['tasks'])}
        elif a.cmd=='submit':
            m=manifest(root);resp=w.read(a.responses);result=w.review_responses(m,resp,b,t,w.digest(w.snapshot(t)),c,root);out=next_dir(root,'ledger');out.mkdir();w.write(out/'ledger.json',result);result={'ledger':str(out/'ledger.json'),'sha256':w.sha(out/'ledger.json'),'missing':result['missing'],'missing_acceptance':result['missing_acceptance'],'missing_finding_reviews':ts.missing_reviews(c,result),'status':result['status']}
        elif a.cmd=='review':
            d=latest(root,'ledger');w.require(d,'No submitted ledger');p=d/'ledger.json';l=w.read(p);w.require(w.sha(p)==a.approve_ledger_sha256 and l['manifest_sha256']==manifest(root)['manifest_sha256'] and l['target_snapshot']==w.digest(w.snapshot(t)),'Stale or invalid ledger approval');w.require(l['baseline_snapshot']==w.digest(w.snapshot(b)) and l['contract_sha256']==w.digest(c),'Baseline or test contract changed');w.require(not l['missing'],'Missing task responses');w.require(all({r['case_id'] for r in l['responses'][tid].get('acceptance',[])}=={cid for task_id,cid in ac.expected(manifest(root)) if task_id==tid} for tid in l['responses']),'Missing acceptance responses');ts.validate(manifest(root),c.get('finding_groups',[]),c['tests'],True);w.require(not ts.missing_reviews(c,l),'Missing or unresolved finding reviews');w.write(d/'approval.json',{'ledger_sha256':w.sha(p),'approval':'OPERATOR_REVIEWED_ALL_RESPONSES'});result={'status':'REVIEWED_NOT_VERIFIED'}
        elif a.cmd=='report':
            m=manifest(root);plan=w.read(planfile)
            if w.agent_stages(plan):
                proof=plan['discovery_evidence'];p=w.safe_path(root,proof['path']);w.require(w.sha(p)==proof['sha256'],'Recipe discovery evidence changed')
                evidence=w.read(p);log=p.with_name('discover.log');w.require(w.sha(log)==evidence['command']['log_sha256'],'Recipe discovery log changed')
                checks=[{'recipe':x['recipe'],'available':evidence['command']['exit_code']==0 and w.discovered(log,x['recipe'])} for x in plan['stages']]
                routed=w.route_discovery(plan,checks,evidence['command']['exit_code']);w.require(routed is not None and routed['stages']==plan['stages'],'Agent recipe route not supported by discovery evidence')
                for d in sorted(root.glob('rewrite-*')):
                    if (d/'applied.json').is_file():
                        preview=w.read(d/'preview.json');applied=w.read(d/'applied.json');w.require(preview['plan_sha256']==w.digest(plan) and preview['patch_sha256']==applied['patch_sha256']==w.sha(d/'rewrite.patch'),'Hybrid route applied patch evidence changed')
            sg=captured(root,b,'baseline',profiles['baseline']);tg=captured(root,t,'target',profiles['target']);ld=latest(root,'ledger');l=w.read(ld/'ledger.json') if ld else {};ok=bool(ld and (ld/'approval.json').is_file() and w.read(ld/'approval.json')['ledger_sha256']==w.sha(ld/'ledger.json'))
            br=latest_json(root,'test-baseline','test-result.json');tr=latest_json(root,'test-target','test-result.json');curr=w.digest(w.snapshot(t));bcurr=w.digest(w.snapshot(b));stages=[w.read(x/'applied.json') for x in sorted(root.glob('rewrite-*')) if (x/'applied.json').is_file()]
            
            for d0,rec in [(latest(root,'test-baseline'),br),(latest(root,'test-target'),tr)]:
                w.require(w.sha(d0/'maven.log')==rec['run']['log_sha256'] and all(w.sha(d0/'junit'/k)==v for k,v in rec['raw_report_sha256'].items()),'Test evidence changed')
            j=latest(root,'java-target');jb=latest(root,'java-baseline');java_ok=bool(j and jb and w.read(j/'meta.json')['snapshot']==curr and w.read(jb/'meta.json')['snapshot']==bcurr and w.read(j/'effective-java.json')['pass'] and w.read(jb/'effective-java.json')['pass'])
            meta=latest_json(root,'scan','meta.json');rep=latest_json(root,'scan','report.json');w.require(meta['phase']=='POST_REWRITE' and meta['target_snapshot']==curr and meta['baseline_snapshot']==bcurr and meta['graph_identity']==w.graph_identity(tg),'Final post-rewrite scan required on current source/target')
            w.require(all(w.snapshot(t).get(k)==v and w.snapshot(b).get(k)==v for k,v in c['protected'].items()),'Protected tests changed')
            for response in l.get('responses',{}).values():
                for case in response.get('acceptance',[])+response.get('finding_reviews',[]):
                    for ref in case['evidence']:
                        refs=w.resolve_response_refs([ref],b,t,root);w.require(refs[0]['sha256']==ref['sha256'],'Acceptance or finding evidence changed')
            result=w.quality(m,l,ok,c,br,tr,sg,tg,plan,stages,curr,bcurr,java_ok,rep['preflight']['status']=='BLOCK',w.jackson_policy(b,t),a.approve_jackson_target_sha256,a.jackson_exception_reason);result.update(maven_mode=maven_mode,recipe_stages=stages,recipe_execution_plan=plan['stages'],agent_recipe_stages=w.agent_stages(plan),source_boot_versions=w.boot_versions(sg),target_boot_versions=w.boot_versions(tg),baseline_test=br,target_test=tr,protected_tests=c['protected'],dependency_diff=rep.get('dependency_diff'),coverage_gaps=rep.get('knowledge_coverage_gaps',[]));out=next_dir(root,'report');out.mkdir();w.write(out/'summary-report.json',result)
            lines=['# Enterprise Modernization v0.15.2 — Summary',f"Gate: **{result['gate']}**",f'Maven mode (requested): {maven_mode}',f"Task statistics: {result['task_stats']}",'', 'Migration route: '+str([(x['stage'],x.get('method','OPENREWRITE')) for x in plan['stages']]),'','Issues: '+', '.join(result['issues']),'','MariaDB JDBC policy: '+result['dependency_security']['target']['status'], 'Resolved MariaDB JDBC: '+str(result['dependency_security']['target']['rows']),'','Jackson compatibility candidates requiring separate approval: '+str(len(result['jackson_compatibility']['findings'])),'Jackson exception approved: '+str(bool(result['jackson_compatibility_exception'])),'','| Rule | Task | Locations | Status | Decision | Reason |','|---|---|---:|---|---|---|']
            for row in result['tasks']:
                x=row['response'] or {};lines.append('| '+' | '.join(str(k).replace('|','\\|').replace('\n',' ') for k in (row['rule_id'],row['task_id'],len(row.get('locations',[])),row['status'],x.get('decision',''),x.get('reason','')))+' |')
            lines.extend(['','## Finding groups','', 'Frozen groups: '+str(len(result['finding_group_plan'])), 'Missing or unresolved group reviews: '+str(len(result['missing_finding_reviews'])), 'Full location evidence, group plans and reviews: summary-report.json.',''])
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
