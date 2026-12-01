"""Managed workflow for trusted local operators. Not an OS sandbox."""
import argparse, contextlib, io, json, os, sys, uuid
from pathlib import Path
import workflow14 as w
import dependency_security as ds

STEPS=('CAPTURE_BASELINE','PLAN','REPOSITORY_PREFLIGHT','BASELINE_SCAN','CHARACTERIZATION','BASELINE_VERIFY','BASELINE_JAVA','BASELINE_REFRESH','REWRITE','TARGET_CAPTURE','TARGET_SCAN','REMEDIATION','FINAL_BASELINE_VERIFY','FINAL_BASELINE_JAVA','FINAL_BASELINE_CAPTURE','FINAL_TARGET_CAPTURE','FINAL_TARGET_SCAN','TARGET_VERIFY','TARGET_JAVA','RESPONSE','REVIEW','GATE','COMPLETE')
SOFT={'CAPTURE_BASELINE','PLAN','REPOSITORY_PREFLIGHT','BASELINE_VERIFY','BASELINE_JAVA','BASELINE_REFRESH','REWRITE','TARGET_CAPTURE','FINAL_BASELINE_VERIFY','FINAL_BASELINE_JAVA','FINAL_BASELINE_CAPTURE','FINAL_TARGET_CAPTURE','TARGET_VERIFY','TARGET_JAVA','REVIEW'}
SAFE_ERRORS=('Graph acquisition incomplete:', 'Missing capture-', 'Stale dependency capture', 'Baseline Boot dependency must resolve', 'Recipe discovery failed or recipe unavailable','OpenRewrite dry run failed','Maven unavailable','Run verification with actual requested JDK','Missing task responses','Missing acceptance responses','Missing or unresolved finding reviews')

def is_managed_command(argv):
    args=list(argv);session=None
    if '--session' in args:
        i=args.index('--session')
        if i+1<len(args):session=Path(args[i+1]);del args[i:i+2]
    if not args:return False
    return args[0] in {'start','next','status','resume','approve'} or (args[0] in {'submit','report'} and session is not None and (session/'workflow-state.json').exists())

def atomic(p,data):
    p=Path(p);tmp=p.with_name(p.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with tmp.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,p)
    finally:
        if tmp.exists():tmp.unlink()

class Engine:
    def __init__(self,root):
        self.root=Path(root).resolve();self.path=self.root/'workflow-state.json';self.s=w.read(self.path)
        w.require(self.s['schema']=='0.15','Unsupported managed workflow state')
    @contextlib.contextmanager
    def locked(self):
        p=self.root/'workflow.lock'
        try:
            with p.open('x') as f:f.write(str(os.getpid()))
        except FileExistsError:raise ValueError('Session locked; inspect owner before manual recovery. Never auto-delete lock.')
        try:self.s=w.read(self.path);yield
        finally:p.unlink()
    def save(self,event,detail=None):
        self.s['revision']+=1;self.s['last_event']=event
        self.s['history'].append({'revision':self.s['revision'],'step':self.s['step'],'event':event,'detail':detail})
        atomic(self.path,self.s)
    def advance(self,step=None):
        self.s['step']=step or STEPS[STEPS.index(self.s['step'])+1];self.s['pending']=None;self.save('ADVANCED')
    def binding(self):
        from modernize import latest
        refs={}
        for prefix,name in [('tasks','manifest.json'),('contract','contract.json'),('rewrite','preview.json'),('ledger','ledger.json')]:
            p=latest(self.root,prefix)
            if p and (p/name).is_file():refs[prefix]=w.sha(p/name)
        for name in ('recipe-plan.json','session.json','profiles.json'):
            p=self.root/name
            if p.is_file():refs[name]=w.sha(p)
        return {'baseline':w.digest(w.snapshot(self.root/'baseline')),'target':w.digest(w.snapshot(self.root/'target')),'refs':refs}
    def snapshots(self):
        return {side:w.digest(w.snapshot(self.root/side)) for side in ('baseline','target')}
    def response_binding(self):
        v=self.binding();v['refs'].pop('ledger',None);return v
    def final_evidence(self):
        from modernize import latest
        refs={}
        for prefix in ('capture-baseline','capture-target','test-baseline','test-target','java-baseline','java-target','scan','ledger','report','contract','tasks'):
            d=latest(self.root,prefix)
            if d:
                for p in sorted(d.rglob('*')):
                    if p.is_file():refs[p.relative_to(self.root).as_posix()]=w.sha(p)
        for d in sorted(self.root.glob('rewrite-*')):
            for name in ('preview.json','applied.json','rewrite.patch'):
                p=d/name
                if p.is_file():refs[p.relative_to(self.root).as_posix()]=w.sha(p)
        plan=self.root/'recipe-plan.json'
        if plan.is_file():
            proof=w.read(plan).get('discovery_evidence')
            if proof:
                p=w.safe_path(self.root,proof['path']);refs[proof['path']]=w.sha(p);refs[p.with_name('discover.log').relative_to(self.root).as_posix()]=w.sha(p.with_name('discover.log'))
        return w.digest(refs)
    def check_integrity(self):
        from modernize import contract
        b=w.snapshot(self.root/'baseline');t=w.snapshot(self.root/'target');orig=w.read(self.root/'session.json')['original'];c=contract(self.root)
        w.require({k:v for k,v in b.items() if not w.is_test(k)}=={k:v for k,v in orig.items() if not w.is_test(k)},'Baseline production files changed')
        w.require(all(b.get(k)==v for k,v in orig.items() if w.is_test(k)),'Original baseline tests changed')
        w.require(all(b.get(k)==v and t.get(k)==v for k,v in c['protected'].items()),'Frozen test integrity violation')
        if not (self.s.get('pending') or {}).get('kind')=='AGENT' and self.s.get('checkpoint'):
            w.require(self.s['checkpoint']=={'baseline':w.digest(b),'target':w.digest(t)},'Worktree changed outside authorized Agent handoff; restore checkpoint before continuing')
    def pending(self,kind,detail,choices=None):
        p={'id':uuid.uuid4().hex,'kind':kind,'step':self.s['step'],'detail':detail,'choices':choices or []}
        if kind in ('APPROVAL','SOFT_BLOCK','HARD_BLOCK'):p['binding']=self.binding()
        self.s['pending']=p;self.save('WAITING_'+kind);return p
    def invoke(self,*args,defer=False):
        from modernize import main
        out,err=io.StringIO(),io.StringIO()
        with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):rc=main(['--session',str(self.root),*map(str,args)],managed=True,defer=defer)
        stdout,stderr=out.getvalue(),err.getvalue()
        try:data=json.loads(stdout)
        except (ValueError,TypeError):data=None
        r={'command':list(map(str,args)),'exit_code':rc,'stdout':stdout,'stderr':stderr,'result':data}
        p=self.root/'engine-actions';p.mkdir(exist_ok=True);w.write(p/(uuid.uuid4().hex+'.json'),r);return r
    def action(self,*args,defer=False):
        self.s['in_flight']=list(args);self.save('START_ACTION')
        r=self.invoke(*args,defer=defer);self.s['in_flight']=None;self.save('ACTION_RESULT',{'command':r['command'],'exit':r['exit_code']});return r
    def fail(self,r):
        step=self.s['step'];msg=r.get('stderr','').strip();soft=step in SOFT and (r['exit_code']==2 or any(x in msg for x in SAFE_ERRORS))
        choices=['retry'];kind='HARD_BLOCK'
        if step in ('PLAN','REPOSITORY_PREFLIGHT') and soft and not any((d/'applied.json').exists() for d in self.root.glob('rewrite-*')) and not any((d/'preview.json').exists() for d in self.root.glob('rewrite-*')):choices.append('replace-recipe')
        if soft and self.s['policy']!='strict':choices.append('defer');kind='SOFT_BLOCK'
        if step in ('TARGET_VERIFY','TARGET_JAVA') and self.s['repair_count']<self.s['max_repairs'] and soft:choices.append('repair')
        if soft and self.s['policy']=='flexible' and step in ('BASELINE_VERIFY','BASELINE_JAVA','BASELINE_REFRESH','FINAL_BASELINE_VERIFY','FINAL_BASELINE_JAVA'):
            self.s['warnings'].append({'step':step,'reason':'Flexible policy deferred baseline readiness','detail':r});self.s['defer_readiness']=True;self.advance();return
        self.pending(kind,{'result':r,'classification':'OPERATIONAL_READINESS' if soft else 'INTEGRITY_OR_UNCLASSIFIED'},choices)
    def build(self,cmd,*args,jdk=None):
        if not self.s['build_approved']:
            self.pending('APPROVAL',{'type':'BUILD','message':'Authorize Maven execution using configured repositories.'},['approve']);return None
        opts=['--execute-approved-build'];opts+=['--java-home',jdk] if jdk else []
        return self.action(cmd,*args,*opts,defer=self.s['defer_readiness'])
    def static_scan(self,phase):
        from modernize import new_manifest,next_dir
        from migration_scan import analyze
        from decision_router import route
        b,t=self.root/'baseline',self.root/'target';cfg=w.read(self.root/'session.json')['config'];p=b if phase=='BASELINE' else t
        r=analyze(p,cfg,ast=True,max_hits_per_rule=None);w.require(r['route']['status']=='CANDIDATES_SELECTED','Unsupported scanner route');route(r,b,t)
        plan=self.root/'recipe-plan.json'
        if plan.is_file():r.setdefault('workflow_findings',[]).extend(w.stage_findings(w.read(plan)))
        d=next_dir(self.root,'scan');d.mkdir();w.write(d/'report.json',r);w.write(d/'meta.json',{'phase':phase,'evidence_scope':'STATIC_ONLY_UNATTESTED','baseline_snapshot':w.digest(w.snapshot(b)),'target_snapshot':w.digest(w.snapshot(t)),'graph_identity':None});new_manifest(self.root,r,phase);self.save('STATIC_SCAN',str(d))
    def capture_available(self,side):
        from modernize import captured
        try:captured(self.root,self.root/side,side,w.read(self.root/'profiles.json')[side]);return True
        except (ValueError,OSError,KeyError,TypeError):return False
    def preflight(self):
        plan=w.read(self.root/'recipe-plan.json');s=w.read(self.root/'session.json');project=self.root/'target'
        d=self.root/'repository-preflight'/uuid.uuid4().hex;d.mkdir(parents=True)
        before=self.binding();r=w.maven(project,w.rewrite_args(plan,'discover'),d/'discover.log',True,self.s['rewrite_java'],w.read(self.root/'profiles.json')['target'],s.get('maven_mode','online'))
        checks=[{'recipe':x['recipe'],'available':r['exit_code']==0 and w.discovered(d/'discover.log',x['recipe'])} for x in plan['stages']]
        w.require(before==self.binding(),'Discovery modified project');result={'command':r,'recipes':checks,'log':str(d/'discover.log'),'scope':'Pinned plugin/recipe discovery only; not all target transitive artifacts'};w.write(d/'result.json',result)
        routed=w.route_discovery(plan,checks,r['exit_code'])
        if routed is None:self.fail({'exit_code':2,'stderr':'Recipe discovery failed or recipe unavailable','result':result});return
        if w.agent_stages(routed):
            routed['discovery_evidence']={'path':(d/'result.json').relative_to(self.root).as_posix(),'sha256':w.sha(d/'result.json')}
            w.write(d/'original-plan.json',plan)
            atomic(self.root/'recipe-plan.json',routed)
            self.s['warnings'].append({'step':'REPOSITORY_PREFLIGHT','reason':'Missing trailing Boot 4.1 recipe; retain available Rewrite prefix and assign remaining stage to Agent + rules','route':routed['stages']})
            self.save('HYBRID_RECIPE_ROUTE',routed['stages'])
        self.advance()
    def step(self):
        from modernize import latest, manifest, contract
        if self.s['pending'] or self.s['step']=='COMPLETE':return
        if self.s['in_flight']:raise ValueError('Interrupted action; inspect artifacts before recovery. No automatic replay.')
        self.check_integrity();step=self.s['step'];r=None
        if step in ('CAPTURE_BASELINE','BASELINE_REFRESH','FINAL_BASELINE_CAPTURE','TARGET_CAPTURE','FINAL_TARGET_CAPTURE'):
            r=self.build('capture','--side','baseline' if 'BASELINE' in step else 'target')
        elif step=='PLAN':
            if not self.capture_available('baseline') or not self.s['plugin_version'] or not self.s['recipe_artifacts']:
                self.fail({'exit_code':2,'stderr':'Observed baseline graph or pinned Recipe coordinates missing'});return
            args=['--plugin-version',self.s['plugin_version']]
            for x in self.s['recipe_artifacts']:args+=['--recipe-artifact',x]
            r=self.action('plan',*args)
        elif step=='REPOSITORY_PREFLIGHT':
            if self.s['rewrite_skipped']:self.advance();return
            if not self.s['build_approved']:self.pending('APPROVAL',{'type':'BUILD'},['approve']);return
            self.s['in_flight']=['repository-preflight'];self.save('START_ACTION');self.preflight();self.s['in_flight']=None;self.save('ACTION_RESULT');return
        elif step in ('BASELINE_SCAN','TARGET_SCAN','FINAL_TARGET_SCAN'):
            phase='BASELINE' if step=='BASELINE_SCAN' else 'POST_REWRITE'
            if not self.capture_available('baseline') or (phase=='POST_REWRITE' and not self.capture_available('target')):
                if self.s['policy']=='strict':self.fail({'exit_code':3,'stderr':'Required capture unavailable'});return
                self.static_scan(phase);self.s['warnings'].append({'step':step,'reason':'Static-only fallback; no captured graph'});self.advance();return
            r=self.action('scan','--phase',phase)
        elif step in ('CHARACTERIZATION','REMEDIATION'):
            r=self.action('acceptance-template');w.require(r['exit_code']==0,'Cannot generate acceptance template')
            plan=self.root/'recipe-plan.json';fallback=w.agent_stages(w.read(plan)) if plan.is_file() else []
            self.pending('AGENT',{'type':'CONTRACT','template':r['result']['file'],'manifest':str(latest(self.root,'tasks')/'manifest.json'),'instructions':'Read rule/case/group evidence; add identical tests to both worktrees; edit target production only during REMEDIATION. Submit contract JSON. Unresolved cases remain BLOCKED.'+(' Missing trailing Boot 4.1 composite: during REMEDIATION inspect actual intermediate version, migrate to the exact requested target with Knowledge Pack rules (including SB41 and component deltas), and account for SYSTEM-AGENT-RECIPE-STAGE. Do not change production during CHARACTERIZATION.' if fallback else ''),'agent_recipe_stages':fallback,'target_before':w.digest({k:v for k,v in w.snapshot(self.root/'target').items() if not w.is_test(k)})});return
        elif step in ('BASELINE_VERIFY','FINAL_BASELINE_VERIFY','TARGET_VERIFY'):
            side='target' if step=='TARGET_VERIFY' else 'baseline';r=self.build('verify','--side',side,jdk=self.s[side+'_java'])
        elif step in ('BASELINE_JAVA','FINAL_BASELINE_JAVA','TARGET_JAVA'):
            side='target' if step=='TARGET_JAVA' else 'baseline';r=self.build('effective-java','--side',side,jdk=self.s[side+'_java'])
        elif step=='REWRITE':
            if self.s['rewrite_skipped']:self.advance();return
            plan=w.read(self.root/'recipe-plan.json');dirs=sorted(self.root.glob('rewrite-*'));applied=[d for d in dirs if (d/'applied.json').is_file()]
            if len(applied)==len(w.rewrite_stages(plan)):self.advance();return
            if self.s['policy']!='strict' and not self.s['defer_readiness']:
                from modernize import acceptance_preflight
                try:acceptance_preflight(self.root,self.root/'baseline',self.root/'target',manifest(self.root),contract(self.root))
                except (ValueError,OSError) as e:
                    acceptance_preflight(self.root,self.root/'baseline',self.root/'target',manifest(self.root),contract(self.root),True)
                    self.pending('SOFT_BLOCK',{'type':'DEFER_READINESS','reason':str(e)},['retry','defer']);return
            r=self.build('dry-run',jdk=self.s['rewrite_java'])
            if r and r['exit_code']==0:
                self.pending('APPROVAL',{'type':'PATCH','preview':str(latest(self.root,'rewrite')/'preview.json'),'patch_sha256':r['result']['patch_sha256'],'jackson':r['result']['jackson_compatibility']},['approve'] if self.s['policy']=='strict' else ['approve','defer']);return
        elif step=='RESPONSE':
            r=self.action('response-template');w.require(r['exit_code']==0,'Cannot generate response template');self.pending('AGENT',{'type':'RESPONSE','template':r['result']['file'],'manifest':str(latest(self.root,'tasks')/'manifest.json'),'instructions':'No code edits. Submit all task/case/group responses. If changes needed request repair.','binding':self.response_binding()},(['repair'] if self.s['repair_count']<self.s['max_repairs'] else [])+(['defer'] if self.s['policy']!='strict' else []));return
        elif step=='REVIEW':
            p=latest(self.root,'ledger')/'ledger.json';self.pending('APPROVAL',{'type':'LEDGER','ledger':str(p),'sha256':w.sha(p),'jackson':w.jackson_policy(self.root/'baseline',self.root/'target')},['approve']+(['defer'] if self.s['policy']!='strict' else [])+(['repair'] if self.s['repair_count']<self.s['max_repairs'] else []));return
        elif step=='GATE':
            opts=[]
            if self.s.get('jackson_final'):opts=['--approve-jackson-target-sha256',self.s['jackson_final']['sha256'],'--jackson-exception-reason',self.s['jackson_final']['reason']]
            r=self.action('report',*opts);self.s['gate_exit']=r['exit_code'];self.s['gate_result']=r;self.s['final_binding']=self.binding();self.s['final_evidence']=self.final_evidence()
            if r['exit_code']!=0 and self.s['repair_count']<self.s['max_repairs']:
                self.pending('SOFT_BLOCK',{'type':'FINAL_GATE','result':r,'message':'Gate not passed. Repair or finish with unverified/partial status.'},['repair','finish']);return
            self.advance();return
        if r is None:return
        if r['exit_code']==0:self.advance()
        else:self.fail(r)
    def repair(self,reason):
        w.require(self.s['repair_count']<self.s['max_repairs'],'Repair limit reached');self.s['repair_count']+=1;self.s.pop('jackson_final',None);self.s['warnings'].append({'step':self.s['step'],'reason':'Repair requested: '+reason});self.advance('REMEDIATION')
    def approve(self,a):
        p=self.s['pending'];w.require(p and p['id']==a.action,'Stale or invalid action ID');w.require(a.decision in p['choices'],'Decision not permitted');w.require(a.reason.strip(),'Reason required');self.check_integrity()
        if 'binding' in p and a.decision not in ('retry','repair'):w.require(p['binding']==self.binding(),'Approval inputs changed; do not approve stale evidence')
        self.save('OPERATOR_DECISION',{'action':p['id'],'decision':a.decision,'reason':a.reason})
        if a.decision=='repair':
            w.require(self.s['checkpoint']==self.snapshots(),'Restore checkpoint before requesting repair');self.repair(a.reason);return
        if a.decision=='finish':self.advance('COMPLETE');return
        if a.decision=='replace-recipe':
            import re
            w.require(a.plugin_version and re.fullmatch(r'\d+(?:\.\d+){1,4}',a.plugin_version) and a.recipe_artifact,'Provide pinned replacement plugin and recipe coordinates')
            w.require(all(re.fullmatch(r'[\w.-]+:[\w.-]+:\d+(?:\.\d+){1,4}(?:[.-][\w.-]+)?',x) and not re.search('SNAPSHOT|LATEST|RELEASE',x,re.I) for x in a.recipe_artifact),'Replacement coordinates must be pinned')
            old=self.root/'recipe-plan.json'
            if old.exists():
                d=self.root/'recipe-plan-history';d.mkdir(exist_ok=True);old.rename(d/(uuid.uuid4().hex+'.json'))
            self.s['plugin_version']=a.plugin_version;self.s['recipe_artifacts']=a.recipe_artifact;self.s['rewrite_skipped']=False;self.advance('PLAN');return
        if a.decision=='retry':self.s['pending']=None;self.save('RETRY_REQUESTED');return
        if a.decision=='defer':
            step=self.s['step'];self.s['warnings'].append({'step':step,'reason':a.reason,'detail':p['detail']});self.s['pending']=None
            if p['detail'].get('type')=='DEFER_READINESS':self.s['defer_readiness']=True;self.save('READINESS_DEFERRED');return
            if step=='RESPONSE':self.advance('GATE');return
            if step in ('PLAN','REPOSITORY_PREFLIGHT','REWRITE'):self.s['rewrite_skipped']=True
            if step in ('BASELINE_VERIFY','BASELINE_JAVA','BASELINE_REFRESH'):self.s['defer_readiness']=True
            self.advance();return
        typ=p['detail']['type']
        if typ=='BUILD':self.s['build_approved']=True;self.s['pending']=None;self.save('BUILD_APPROVED');return
        if typ=='PATCH':
            opts=['--approve-patch-sha256',p['detail']['patch_sha256']]
            if a.jackson_sha256:opts+=['--approve-jackson-patch-sha256',a.jackson_sha256,'--jackson-exception-reason',a.jackson_reason or '']
            r=self.action('apply',*opts,defer=self.s['defer_readiness'])
            if r['exit_code']==0:self.s['pending']=None;self.s['checkpoint']=self.snapshots();self.save('PATCH_APPLIED');return
            self.save('PATCH_REJECTED',r);return
        if typ=='LEDGER':
            if a.jackson_sha256:w.require(a.jackson_sha256==p['detail']['jackson']['target_snapshot'] and a.jackson_reason and a.jackson_reason.strip(),'Invalid final Jackson exception');self.s['jackson_final']={'sha256':a.jackson_sha256,'reason':a.jackson_reason}
            r=self.action('review','--approve-ledger-sha256',p['detail']['sha256'])
            if r['exit_code']==0:self.advance()
            else:self.fail(r)
    def submit(self,a):
        p=self.s['pending'];w.require(p and p['kind']=='AGENT' and p['id']==a.action,'No matching Agent handoff');self.check_integrity()
        if p['detail']['type']=='RESPONSE':
            w.require(p['detail']['binding']==self.response_binding(),'Source changed after response handoff; request repair');r=self.action('submit','--responses',str(a.file.resolve()))
        else:
            if self.s['step']=='CHARACTERIZATION':w.require(p['detail']['target_before']==w.digest({k:v for k,v in w.snapshot(self.root/'target').items() if not w.is_test(k)}),'Target production changed before Rewrite')
            r=self.action('freeze-tests','--contract',str(a.file.resolve()))
        if r['exit_code']==0:
            if p['detail']['type']=='RESPONSE' and any(r['result'].get(k) for k in ('missing','missing_acceptance','missing_finding_reviews')):
                self.save('SUBMISSION_INCOMPLETE',r);return
            self.s['checkpoint']=self.snapshots();self.advance()
        else:self.save('SUBMISSION_REJECTED',r)
    def report(self):
        from modernize import latest
        d=latest(self.root,'report');gate=w.read(d/'summary-report.json') if d and (d/'summary-report.json').is_file() else None
        final=self.s['step']=='COMPLETE';verified=final and self.s.get('gate_exit')==0 and gate and gate.get('gate')=='PASS_SCOPED' and self.s.get('final_binding')==self.binding() and self.s.get('final_evidence')==self.final_evidence()
        # Prior release reports cannot certify a newly introduced mandatory policy.
        security_current=False
        if verified:
            from modernize import captured
            try:
                profiles=w.read(self.root/'profiles.json')
                security=ds.report(captured(self.root,self.root/'baseline','baseline',profiles['baseline']),captured(self.root,self.root/'target','target',profiles['target']))
                security_current=gate.get('dependency_security')==security and not ds.gate_issues(security)
            except (ValueError,OSError,KeyError,TypeError):pass
            verified=bool(security_current)
        stale_security=bool(final and gate and gate.get('gate')=='PASS_SCOPED' and not gate.get('dependency_security'))
        status='PASS_SCOPED' if verified else 'PARTIALLY_MIGRATED' if final else 'IN_PROGRESS'
        if final and not verified and self.s.get('final_binding')==self.binding() and self.s.get('final_evidence')==self.final_evidence() and gate and gate.get('target_boot_versions')==[w.read(self.root/'session.json')['config']['target']['spring_boot_version']] and gate.get('tasks') and all(x.get('response') and x['response'].get('decision') not in ('BLOCKED','VALIDATION_REQUIRED') for x in gate['tasks']):status='MIGRATED_UNVERIFIED'
        if self.s['pending'] and self.s['pending']['kind'] in ('HARD_BLOCK','SOFT_BLOCK'):status='BLOCKED'
        result={'session':str(self.root),'status':status,'verification_gate':'PASS_SCOPED' if verified else 'BLOCKED' if final else 'NOT_VERIFIED','workflow':self.s,'legacy_report':str(d) if d else None,'issues':(gate.get('issues',[])+(['MARIADB_JDBC_POLICY_REVALIDATION_REQUIRED'] if stale_security else [])) if final and gate else []}
        atomic(self.root/'workflow-report.json',result);return result
    def status(self):return {'session':str(self.root),'step':self.s['step'],'pending':self.s['pending'],'policy':self.s['policy'],'warnings':self.s['warnings'],'repair_count':self.s['repair_count'],'revision':self.s['revision'],'in_flight':self.s['in_flight'],'last_event':self.s.get('last_event'),'last_detail':self.s['history'][-1]['detail'] if self.s['history'] else None}

def cli(argv):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--session',type=Path);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('start');a.add_argument('--project',type=Path,required=True);a.add_argument('--config',type=Path,required=True);a.add_argument('--policy',choices=['balanced','flexible','strict'],default='balanced');a.add_argument('--maven-mode',choices=['online','offline'],default='online');a.add_argument('--source-profiles');a.add_argument('--target-profiles');a.add_argument('--plugin-version');a.add_argument('--recipe-artifact',action='append',default=[]);a.add_argument('--baseline-java');a.add_argument('--target-java');a.add_argument('--rewrite-java');a.add_argument('--execute-approved-build',action='store_true');a.add_argument('--approve-working-tree-snapshot',action='store_true');a.add_argument('--max-repairs',type=int,default=3)
    for name in ('next','resume'):a=sub.add_parser(name);a.add_argument('--one',action='store_true')
    sub.add_parser('status');sub.add_parser('report')
    a=sub.add_parser('approve');a.add_argument('--action',required=True);a.add_argument('--decision',choices=['approve','retry','defer','repair','finish','replace-recipe'],required=True);a.add_argument('--reason',required=True);a.add_argument('--jackson-sha256');a.add_argument('--jackson-reason');a.add_argument('--plugin-version');a.add_argument('--recipe-artifact',action='append',default=[])
    a=sub.add_parser('submit');a.add_argument('--action',required=True);a.add_argument('--file',type=Path,required=True)
    a=p.parse_args(argv)
    try:
        if a.cmd=='start':
            w.require(0<=a.max_repairs<=10,'Repair limit must be 0..10');w.require(a.policy!='strict' or not a.approve_working_tree_snapshot,'Strict mode requires clean Git')
            r=w.init(a.project,a.session,a.config,a.maven_mode,allow_dirty=a.approve_working_tree_snapshot);root=Path(r['session']);w.write(root/'profiles.json',{'baseline':a.source_profiles,'target':a.target_profiles})
            s={'schema':'0.15','revision':0,'step':STEPS[0],'policy':a.policy,'pending':None,'in_flight':None,'warnings':[],'history':[],'plugin_version':a.plugin_version,'recipe_artifacts':a.recipe_artifact,'baseline_java':a.baseline_java,'target_java':a.target_java,'rewrite_java':a.rewrite_java,'build_approved':a.execute_approved_build,'defer_readiness':False,'rewrite_skipped':False,'repair_count':0,'max_repairs':a.max_repairs,'checkpoint':{side:w.digest(w.snapshot(root/side)) for side in ('baseline','target')}};w.write(root/'workflow-state.json',s);print(json.dumps({**r,**Engine(root).status()},ensure_ascii=False,indent=2));return 0
        w.require(a.session is not None,'Explicit --session required');e=Engine(a.session)
        if a.cmd=='status':print(json.dumps(e.status(),ensure_ascii=False,indent=2));return 0
        with e.locked():
            if a.cmd=='report':result=e.report()
            elif a.cmd=='approve':w.require(not e.s['in_flight'],'Interrupted action; no automatic replay');e.approve(a);result=e.status()
            elif a.cmd=='submit':w.require(not e.s['in_flight'],'Interrupted action; no automatic replay');e.submit(a);result=e.status()
            else:
                for _ in range(100):
                    if e.s['pending'] or e.s['step']=='COMPLETE':break
                    e.step()
                    if a.one:break
                result=e.status()
        print(json.dumps(result,ensure_ascii=False,indent=2));return 0
    except (ValueError,OSError,KeyError,TypeError,RuntimeError) as ex:print('BLOCKED: '+str(ex),file=sys.stderr);return 3
