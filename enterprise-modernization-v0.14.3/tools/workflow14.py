"""v0.14 staged migration, Maven-first. Local trusted projects only.
Never execute Maven without explicit approval. The local operator owns the evidence store.
"""
import hashlib,json,re,subprocess,shutil,os,collections,tempfile,xml.etree.ElementTree as ET
from pathlib import Path,PurePosixPath
from decision_router import digest
from inventory import import_tree
from recipe_guard import review as patch_review
from jackson_guard import compare as jackson_compare
import acceptance_gate as ac
ROOT=Path(__file__).resolve().parents[1]

def require(ok,msg):
    if not ok: raise ValueError(msg)
def read(p):return json.loads(Path(p).read_text(encoding='utf8'))
def write(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x',encoding='utf8') as f:json.dump(x,f,indent=2,ensure_ascii=False);f.write('\n')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def git(p,*args):
    r=subprocess.run(['git','-C',str(p),*args],stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=False)
    require(r.returncode==0,'Git failed: '+args[0]);return r.stdout

def safe_path(root,rel):
    require(isinstance(rel,str) and rel and '\\' not in rel and not re.search(r'[\x00-\x1f:]',rel),'Unsafe path')
    parts=PurePosixPath(rel).parts;require(not rel.startswith('/') and '..' not in parts and '.git' not in parts,'Unsafe path')
    p=Path(root)/rel; require(p.resolve().is_relative_to(Path(root).resolve()) and not any(x.is_symlink() for x in [p,*p.parents] if x!=Path(root).parent),'Linked path')
    return p

def snapshot(root):
    tracked=set(git(root,'ls-files','-z','--cached').decode().split('\0'))-{''};others=set(git(root,'ls-files','-z','--others','--exclude-standard').decode().split('\0'))-{''};result={}
    # Build outputs are not source evidence. Tracked files remain included even in target/.
    others={x for x in others if not {'target','__pycache__'}.intersection(PurePosixPath(x).parts)}
    for rel in sorted(tracked|others):
        p=safe_path(root,rel)
        if not p.exists():continue
        require(p.is_file(),'Submodules or nonregular files unsupported')
        result[rel]=sha(p)
    return result

def is_test(rel):return '/src/test/' in '/'+rel or '/src/it/' in '/'+rel

def init(source,out,config):
    from config_contract import errors
    source=Path(source).resolve(strict=True);out=Path(out).resolve();require(not out.is_relative_to(source) and not source.is_relative_to(out),'Independent session required')
    cfg=read(config);require(not errors(cfg),'Invalid migration config')
    from validate_migration import evaluate,load_json
    p=evaluate(cfg,load_json(ROOT/'compatibility/java-minimums.json'));require(p['status']!='BLOCK','Preflight blocks migration')
    require(git(source,'rev-parse','--show-toplevel').decode().strip()==str(source),'Use Git root')
    require(not git(source,'status','--porcelain','--untracked-files=all'),'Commit or stash source first')
    require(not git(source,'ls-files','--stage').decode().startswith('160000 ') and not re.search(r'\n160000 ',git(source,'ls-files','--stage').decode()),'Submodules unsupported')
    original=snapshot(source);out.mkdir(parents=True,exist_ok=False)
    git(source,'clone','--no-local','--no-hardlinks','--no-checkout',str(source),str(out/'repo'))
    commit=git(source,'rev-parse','HEAD').decode().strip()
    for side in ('baseline','target'):git(out/'repo','worktree','add','--detach',str(out/side),commit)
    require(all(snapshot(out/s)==original for s in ('baseline','target')),'Snapshot mismatch after checkout')
    write(out/'session.json',{'schema':'0.14','source_commit':commit,'config':cfg,'original':original,'resolved_target_java':p['resolved_target_java']})
    return {'baseline':str(out/'baseline'),'target':str(out/'target')}

def graph_identity(side):
    return digest({'modules':side.get('module_coordinates',[]),'dependencies':sorted(side.get('dependencies',[]),key=lambda x:json.dumps(x,sort_keys=True)),'scope':side.get('capture_scope',{}).get('requested_profiles'),'build_fingerprint':side.get('capture_scope',{}).get('build_fingerprint')})

def boot_versions(side):return sorted({d['version'] for d in side['dependencies'] if d['ga']=='org.springframework.boot:spring-boot'})
def recipe_plan(cfg,side,plugin,artifacts,extra=()):
    from version_router import route
    s=cfg['source']['spring_boot_version'];t=cfg['target']['spring_boot_version'];r=route(s,t)
    require(r['status']=='CANDIDATES_SELECTED','Unsupported migration route')
    require(boot_versions(side)==[s],'Baseline Boot dependency must resolve to declared source version; mixed/missing unsupported')
    require(re.fullmatch(r'\d+(?:\.\d+){1,4}',plugin),'Pin numeric plugin version')
    for a in artifacts:require(re.fullmatch(r'[\w.-]+:[\w.-]+:\d+(?:\.\d+){1,4}(?:[.-][\w.-]+)?',a) and not re.search('SNAPSHOT|LATEST|RELEASE',a,re.I),'Pin recipe artifact versions')
    require(bool(artifacts),'At least one recipe artifact required')
    stages=[]
    for stage in r['stages']:
        minor='4_0' if stage=='spring-boot-3.5-to-4.0' else '4_1' if stage=='spring-boot-4.0-to-4.1' else None
        require(minor is not None,'Unknown stage')
        stages.append({'recipe':'org.openrewrite.java.spring.boot4.UpgradeSpringBoot_'+minor,'stage':stage,'source':'BOOT_COMPOSITE','required':True})
    # Baseline-derived supplemental candidates, not blindly stacked on a composite.
    candidates=[]
    for ga,recipe,note in [('org.springdoc:springdoc-openapi-starter-webmvc-ui','org.openrewrite.java.springdoc.UpgradeSpringDoc_3_0','May already be included in Boot composite'),('org.springdoc:springdoc-openapi-starter-webflux-ui','org.openrewrite.java.springdoc.UpgradeSpringDoc_3_0','May already be included in Boot composite'),('com.fasterxml.jackson.core:jackson-databind','org.openrewrite.java.jackson.UpgradeJackson_2_3','Confirm intentional Jackson 2 islands; composite may cover migration')]:
        found=[{'module':d['module'],'version':d['version']} for d in side['dependencies'] if d['ga']==ga]
        if found and s.startswith('3.5.') and t.startswith('4.'):candidates.append({'ga':ga,'recipe':recipe,'observed':found,'status':'COMPOSITE_COVERAGE_REVIEW','reason':note})
    for name in extra:
        require(re.fullmatch(r'[A-Za-z_][\w.]+',name) and name not in [x['recipe'] for x in stages],'Invalid/duplicate extra recipe')
        stages.append({'recipe':name,'stage':'operator-selected','source':'EXPLICIT_EXTRA','required':True})
    return {'schema':'0.14','source':s,'target':t,'plugin_version':plugin,'artifacts':list(artifacts),'baseline_graph_sha256':graph_identity(side),'stages':stages,'supplemental_candidates':candidates,'target_exact_version_verified':False,'note':'Composite first. Exact patch version checked after execution; no silent Java or target version change. Extras require manual selection.'}

def maven(project,args,log,approved,java_home=None,profiles=None):
    require(approved,'--execute-approved-build required (trusted Maven project)');mvn=shutil.which('mvn');require(mvn,'Maven unavailable')
    require(not profiles or re.fullmatch(r'[A-Za-z0-9_.!,+-]{1,200}',profiles),'Invalid profiles')
    env=os.environ.copy()
    if java_home:
        j=Path(java_home).resolve(strict=True);require((j/'bin/java').is_file(),'Invalid JAVA_HOME');env['JAVA_HOME']=str(j);env['PATH']=str(j/'bin')+os.pathsep+env.get('PATH','')
    cmd=[mvn,'-o','-B','-f',str(Path(project)/'pom.xml')]+(['-P'+profiles] if profiles else [])+args
    with Path(log).open('xb') as f:
        try:r=subprocess.run(cmd,cwd=project,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=1800);code=r.returncode
        except subprocess.TimeoutExpired:code=124
    return {'exit_code':code,'log_sha256':sha(log),'command':cmd,'java_home':env.get('JAVA_HOME')}

def rewrite_args(plan,goal,recipe=None):
    args=['org.openrewrite.maven:rewrite-maven-plugin:'+plan['plugin_version']+':'+goal,'-Drewrite.recipeArtifactCoordinates='+','.join(plan['artifacts'])]
    if recipe:args+=['-Drewrite.activeRecipes='+recipe,'-Drewrite.exportDatatables=true','-Drewrite.runPerSubmodule=false']
    return args

def discovered(log,recipe):
    # Exact token, not a prefix of a similarly named recipe.
    return bool(re.search(r'(?<![\w.])'+re.escape(recipe)+r'(?![\w.])',Path(log).read_text(errors='replace')))

def jackson_policy(baseline,target):
    current=snapshot(target);result=jackson_compare(baseline,target,current)
    result['target_snapshot']=digest(current);result['baseline_snapshot']=digest(snapshot(baseline))
    return result

BAD_PATCH={'UNRECOGNIZED_OR_UNSAFE_PATH','INCONSISTENT_FILE_HEADER','HUNK_WITHOUT_VALID_HEADER','SPECIAL_DIFF_REVIEW','EMPTY_OR_UNRECOGNIZED_DIFF','RENAME_REVIEW'}
def patch_jackson_policy(project,patch,guard):
    if not patch.stat().st_size:return {'requires_separate_approval':False,'findings':[],'unchanged_candidates':[]}
    require(not any(x['code'] in BAD_PATCH for x in guard['findings']),'Unsafe or unsupported patch')
    with tempfile.TemporaryDirectory(prefix='rewrite-policy-') as tmp:
        target=Path(tmp);git(target,'init','-q')
        for rel in guard['files']:
            source=safe_path(project,rel);dest=safe_path(target,rel)
            if source.is_file():dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,dest)
        git(target,'apply','--check',str(patch.resolve()));git(target,'apply',str(patch.resolve()))
        return jackson_compare(project,target,guard['files'])

def jackson_exception(policy,approval,reason,expected):
    if not policy['requires_separate_approval']:return None
    if not (approval==expected and isinstance(reason,str) and reason.strip()):return None
    return {'approved_sha256':approval,'reason':reason.strip(),'findings':policy['findings']}

def dry_run(project,plan,index,out,approved,profiles=None,java_home=None):
    project=Path(project);out=Path(out);out.mkdir(parents=True,exist_ok=False);before=snapshot(project);recipe=plan['stages'][index]['recipe']
    r=maven(project,rewrite_args(plan,'discover'),out/'discover.log',approved,java_home,profiles)
    require(r['exit_code']==0 and discovered(out/'discover.log',recipe),'Recipe discovery failed or recipe unavailable')
    require(snapshot(project)==before,'Discovery modified project')
    # Old patches must never be mistaken for fresh output.
    candidates=list(project.rglob('target/rewrite/rewrite.patch'))
    for p in candidates:
        require(not p.is_symlink() and p.resolve().is_relative_to(project.resolve()),'Unsafe stale patch');p.unlink()
    r2=maven(project,rewrite_args(plan,'dryRun',recipe),out/'dry-run.log',approved,java_home,profiles)
    require(r2['exit_code']==0,'OpenRewrite dry run failed; see log')
    require(snapshot(project)==before,'Dry run modified project')
    candidates=[p for p in project.rglob('target/rewrite/rewrite.patch') if p.is_file() and p.stat().st_size]
    require(len(candidates)<=1,'Multiple module patches: review manually; no guessed merge')
    patch=out/'rewrite.patch'
    if candidates:
        require(candidates[0]==project/'target/rewrite/rewrite.patch' and not candidates[0].is_symlink(),'Unexpected module patch location')
        require(candidates[0].stat().st_size<=10_000_000,'Patch too large');shutil.copyfile(candidates[0],patch)
    else:patch.write_bytes(b'')
    guard=patch_review(patch.read_text()) if patch.stat().st_size else {'status':'NO_PATCH_OBSERVED','findings':[],'files':[]}
    tables=out/'datatables';tables.mkdir()
    for i,p in enumerate(sorted(project.rglob('target/rewrite/datatables'))):
        require(not p.is_symlink() and p.resolve().is_relative_to(project.resolve()),'Unsafe data table directory')
        if p.is_dir():
            for j,f in enumerate(sorted(p.rglob('*.csv'))):
                require(f.is_file() and not f.is_symlink() and f.stat().st_size<=20_000_000,'Invalid data table')
                shutil.copyfile(f,tables/f'{i:04d}-{j:04d}-{f.name}')
    broad=patch_jackson_policy(project,patch,guard)
    info={'jackson_compatibility':broad,'recipe':recipe,'stage_index':index,'plan_sha256':digest(plan),'before':digest(before),'patch_sha256':sha(patch),'guard':guard,'discover':r,'dry_run':r2,'status':'PENDING_APPROVAL'}
    write(out/'preview.json',info);return info

def apply_preview(project,plan,out,approval,protected,allow_java_change=False,jackson_approval=None,jackson_reason=None):
    out=Path(out);info=read(out/'preview.json');patch=out/'rewrite.patch'
    require(info['plan_sha256']==digest(plan) and info['before']==digest(snapshot(project)),'Stale preview')
    require(approval==info['patch_sha256']==sha(patch),'Approve exact patch SHA256')
    require(not (out/'applied.json').exists(),'Stage already applied')
    exception=None
    if patch.stat().st_size:
        guard=patch_review(patch.read_text());bad={'UNRECOGNIZED_OR_UNSAFE_PATH','INCONSISTENT_FILE_HEADER','HUNK_WITHOUT_VALID_HEADER','SPECIAL_DIFF_REVIEW','EMPTY_OR_UNRECOGNIZED_DIFF','RENAME_REVIEW'}
        require(not any(x['code'] in bad for x in guard['findings']),'Unsafe or unsupported patch')
        require(allow_java_change or not any(x['code']=='JAVA_VERSION_CHANGE' for x in guard['findings']),'Java version changes forbidden by preserve policy; split or replace Recipe')
        require(not set(guard['files'])&set(protected),'Recipe would alter frozen characterization tests')
        broad=patch_jackson_policy(project,patch,guard)
        exception=jackson_exception(broad,jackson_approval,jackson_reason,approval)
        require(not broad['requires_separate_approval'] or exception is not None,'Broad Jackson compatibility requires separate exact patch approval and reason')
        git(project,'apply','--check',str(patch));git(project,'apply',str(patch))
    require(all(safe_path(project,k).is_file() and sha(safe_path(project,k))==v for k,v in protected.items()),'Protected test changed')
    result={'jackson_compatibility_exception':exception,'recipe':info['recipe'],'patch_sha256':approval,'status':'APPROVED_PATCH_APPLIED' if patch.stat().st_size else 'APPROVED_NO_PATCH','after':digest(snapshot(project))}
    write(out/'applied.json',result);return result

def rule_policy():return read(ROOT/'rules/gap-policy-v014.json')['rules']
def tasks_from(scan,phase,existing=None,include_global=False):
    tasks={t['task_id']:t for t in (existing or {}).get('tasks',[])};policy=rule_policy();catalog={x['id']:x for x in read(ROOT/'catalog.json')['rules']}
    for r in scan.get('evaluations',[]):
        rid=r['rule_id']; p=policy[rid]; hits=r.get('location_evidence',[]) or [{'location':loc,'module':None} for loc in r.get('locations',[])]
        # Preserve each hit and unresolved/negative scope. Never let rescan delete baseline tasks.
        if not hits:hits=[{'location':None,'module':m} for m in r.get('matched_component_modules',[]) or [None]]
        else:hits=hits+[{'location':None,'module':m} for m in r.get('matched_component_modules',[]) if m not in {h.get('module') for h in hits}]
        for hit in hits:
            identity=[rid,hit.get('module'),hit.get('location')];tid='T-'+digest(identity)[:20]
            task=tasks.setdefault(tid,{'task_id':tid,'rule_id':rid,'module':identity[1],'location':identity[2],'level':p['level'],'severity':p['severity'],'verification_strategy':p['verification_strategy'],'test_policy':p['test_policy'],'knowledge_file':catalog[rid]['rule_file'],'coverage':p['coverage'],'observations':[]})
            obs={'phase':phase,'status':r['status'],'applicability':r['applicability'],'evidence':hit}
            if obs not in task['observations']:task['observations'].append(obs)
    for rid in scan.get('unrouted_component_rules_pending_inventory',[]):
        tid='T-'+digest([rid,None,None])[:20];p=policy[rid];t=tasks.setdefault(tid,{'task_id':tid,'rule_id':rid,'module':None,'location':None,'level':p['level'],'severity':p['severity'],'verification_strategy':p['verification_strategy'],'test_policy':p['test_policy'],'knowledge_file':catalog[rid]['rule_file'],'coverage':p['coverage'],'observations':[]});t['observations'].append({'phase':phase,'status':'UNKNOWN','applicability':'UNROUTED_COMPONENT','evidence':{}})
    for gap in scan.get('knowledge_coverage_gaps',[]):
        rid='SYSTEM-KNOWLEDGE-COVERAGE-GAP';tid='T-'+digest([rid,gap['module'],gap['ga'],gap['target_version']])[:20]
        task=tasks.setdefault(tid,{'task_id':tid,'rule_id':rid,'module':gap['module'],'location':None,'level':'L3','test_policy':'REVIEW_OR_EXISTING_TEST','knowledge_file':None,'coverage':'UNREVIEWED_VERSION_RANGE','observations':[]});task['observations'].append({'phase':phase,'status':'UNKNOWN','applicability':'KNOWLEDGE_COVERAGE_GAP','evidence':gap})
    for warning in scan.get('workflow_findings',[]):
        rid=warning['rule_id'];tid='T-'+digest([rid,warning.get('module'),warning.get('key')])[:20]
        task=tasks.setdefault(tid,{'task_id':tid,'rule_id':rid,'module':warning.get('module'),'location':None,'level':'L2','severity':'HIGH','test_policy':'REVIEW_OR_EXISTING_TEST','knowledge_file':None,'coverage':'WORKFLOW_POLICY','observations':[]});obs={'phase':phase,'status':'DETECTED','applicability':'WORKFLOW_POLICY','evidence':warning}
        if obs not in task['observations']:task['observations'].append(obs)
    ac.annotate(tasks,include_global)
    result={'tasks':sorted(tasks.values(),key=lambda t:(t['rule_id'],t['task_id']))};result['manifest_sha256']=digest(result['tasks']);return result

def freeze_contract(baseline,target,original,manifest,contract,previous=None):
    b=snapshot(baseline);t=snapshot(target);require({k:v for k,v in b.items() if not is_test(k)}=={k:v for k,v in original.items() if not is_test(k)},'Baseline production files changed')
    known={x['task_id'] for x in manifest['tasks']};rows={};protected={}
    for row in contract['tests']:
        tid=row['task_id'];require(tid in known and tid not in rows,'Invalid or duplicate test task')
        paths=row['files'];cases=row['cases'];require(paths and cases and len(set(cases))==len(cases),'Test files and exact cases required')
        for path in paths:
            require(is_test(path) and path in b and b[path]==t.get(path),'Test source must be identical in both worktrees');protected[path]=b[path]
        require(all(isinstance(c,str) and c.count('|')==2 for c in cases),'Cases must be module|class|method')
        rows[tid]={'files':paths,'cases':cases}
    # All baseline test changes must be declared. Preserve original test sources as well.
    require(all(k in protected for k in b.keys()|original.keys() if is_test(k) and b.get(k)!=original.get(k)),'Undeclared baseline test changes')
    require(all(k in b for k in original if is_test(k)),'Existing baseline test removed')
    require(all(b[k]==original[k] for k in original if is_test(k)),'Existing baseline test altered; add characterization tests separately')
    if previous:
        require(all(k in rows and set(v['files'])<=set(rows[k]['files']) and set(v['cases'])<=set(rows[k]['cases']) for k,v in previous['tests'].items()),'Previous test contract cannot be overwritten')
        require(all(protected.get(k)==v for k,v in previous['protected'].items()),'Previous expected test changed')
    acceptance=ac.freeze(manifest,contract.get('acceptance',[]),rows,previous)
    return {'tests':rows,'protected':protected,'baseline_snapshot':digest(b),'manifest_sha256':manifest['manifest_sha256'],'acceptance':acceptance}

def junit_cases(project):
    result={}
    for p in sorted(Path(project).rglob('TEST-*.xml')):
        if p.parent.name not in ('surefire-reports','failsafe-reports') or p.parent.parent.name!='target':continue
        require(not p.is_symlink() and p.resolve().is_relative_to(Path(project).resolve()) and p.stat().st_size<20_000_000,'Invalid test report')
        module=p.parent.parent.parent.relative_to(project).as_posix();root=ET.parse(p).getroot()
        for c in root.iter('testcase'):
            key='|'.join([module,c.attrib.get('classname',''),c.attrib.get('name','')]);require(key not in result,'Duplicate test case ID')
            result[key]='SKIP' if c.find('skipped') is not None else 'FAIL' if any(c.find(x) is not None for x in ('failure','error')) else 'PASS'
    return result

def test_run(project,out,approved,profiles,java_home,protected):
    out=Path(out);out.mkdir(parents=True,exist_ok=False);before=snapshot(project)
    require(all(before.get(k)==v for k,v in protected.items()),'Frozen test integrity violation')
    # Remove report dirs before invoking clean verify; no stale report can count as execution.
    for p in Path(project).rglob('*-reports'):
        if p.name in ('surefire-reports','failsafe-reports') and p.parent.name=='target' and p.is_dir():
            require(not p.is_symlink() and p.resolve().is_relative_to(Path(project).resolve()),'Unsafe report directory');shutil.rmtree(p)
    run=maven(project,['clean','verify','-Dmaven.test.skip=false','-DskipTests=false','-DskipITs=false'],out/'maven.log',approved,java_home,profiles)
    cases=junit_cases(project);require(snapshot(project)==before,'Build altered tracked or unignored project files')
    raw=out/'junit';raw.mkdir()
    for i,p in enumerate(sorted(Path(project).rglob('TEST-*.xml'))):
        if p.parent.name in ('surefire-reports','failsafe-reports') and p.parent.parent.name=='target':
            shutil.copyfile(p,raw/f'{i:05d}.xml')
    raw_hashes={p.name:sha(p) for p in raw.iterdir()}
    report={'snapshot':digest(before),'run':run,'cases':cases,'raw_report_sha256':raw_hashes,'status':'PASS' if run['exit_code']==0 and 'PASS' in cases.values() and 'FAIL' not in cases.values() else 'FAIL_OR_NOT_RUN'}
    write(out/'test-result.json',report);return report

def resolve_response_refs(entries,baseline,target,session_root=None):
    refs=[]
    for e in entries:
        require(e['side'] in ('baseline','target','evidence'),'Invalid evidence side');
        if e['side']=='evidence':
            require(session_root and re.fullmatch(r'(?:scan|capture-baseline|capture-target|test-baseline|test-target|rewrite|java-baseline|java-target)-\d{4}/(?:report|paired-baseline|result|test-result|preview|applied|effective-java)\.json',e['path']),'Evidence reference outside known artifacts');p=safe_path(session_root,e['path'])
        else:p=safe_path(baseline if e['side']=='baseline' else target,e['path'])
        require(p.is_file(),'Evidence file missing');
        if 'line' in e:require(type(e['line']) is int and 1<=e['line']<=len(p.read_bytes().splitlines()),'Evidence line invalid')
        refs.append({**e,'sha256':sha(p)})
    return refs

def review_responses(manifest,responses,baseline,target,approved_snapshot,contract,session_root=None):
    require(manifest['manifest_sha256']==digest(manifest['tasks']),'Task manifest changed');require(responses['manifest_sha256']==manifest['manifest_sha256'],'Wrong task manifest');require(responses['target_snapshot']==approved_snapshot==digest(snapshot(target)),'Stale response')
    ids={t['task_id']:t for t in manifest['tasks']};result={}
    for x in responses['results']:
        tid=x['task_id'];require(tid in ids and tid not in result and x['rule_id']==ids[tid]['rule_id'],'Unknown, duplicate or mismatched task')
        require(x['decision'] in ('CHANGE_NEEDED','NO_CHANGE','NOT_APPLICABLE','BLOCKED','VALIDATION_REQUIRED'),'Invalid decision')
        require(isinstance(x.get('reason'),str) and x['reason'].strip(),'Reason required')
        require(isinstance(x.get('changes'),list) and isinstance(x.get('evidence'),list) and isinstance(x.get('tests'),list),'Explicit changes, evidence, tests required')
        require(bool(x['evidence']),'Evidence required')
        refs=resolve_response_refs(x['evidence'],baseline,target,session_root)
        if x['decision']=='CHANGE_NEEDED':
            require(x['changes'] and ids[tid]['level']!='L4','Changes required or L4 forbids speculative patch')
            for rel in x['changes']:
                a=safe_path(baseline,rel);b=safe_path(target,rel);require((a.is_file() or b.is_file()) and (sha(a) if a.is_file() else None)!=(sha(b) if b.is_file() else None),'Claimed change not observed')
        else:require(not x['changes'],'Non-change decision cannot claim modifications')
        require(x['tests']==contract['tests'].get(tid,{}).get('cases',[]),'Test references do not match frozen contract')
        result[tid]={**x,'evidence':refs,'acceptance':ac.validate_response(ids[tid],x,contract,lambda entries:resolve_response_refs(entries,baseline,target,session_root))}
    missing_acceptance=[{'task_id':tid,'case_id':cid} for tid,cid in ac.expected(manifest) if cid not in {r['case_id'] for r in result.get(tid,{}).get('acceptance',[])}]
    return {'manifest_sha256':manifest['manifest_sha256'],'target_snapshot':approved_snapshot,'responses':result,'missing_acceptance':missing_acceptance,'missing':sorted(ids.keys()-result.keys()),'baseline_snapshot':digest(snapshot(baseline)),'contract_sha256':digest(contract),'status':'PENDING_HUMAN_REVIEW'}

def quality(manifest,ledger,approved,contract,baseline_result,target_result,source_side,target_side,plan,stages,current,baseline_current,java_check,preflight_block=False,jackson_policy=None,jackson_approval=None,jackson_reason=None):
    issues=[];rows=[]
    def issue(code):issues.append(code)
    if manifest['manifest_sha256']!=digest(manifest['tasks']):issue('TASK_MANIFEST_CHANGED')
    if not approved:issue('HUMAN_REVIEW_MISSING')
    if ledger.get('manifest_sha256')!=manifest['manifest_sha256'] or ledger.get('target_snapshot')!=current or ledger.get('baseline_snapshot')!=baseline_current or ledger.get('contract_sha256')!=digest(contract):issue('STALE_LEDGER')
    if not manifest['tasks']:issue('EMPTY_TASK_MANIFEST')
    if baseline_result.get('snapshot')!=baseline_current or target_result.get('snapshot')!=current:issue('STALE_TEST_RESULTS')
    if baseline_result.get('status')!='PASS' or target_result.get('status')!='PASS':issue('TEST_EXECUTION_INCOMPLETE')
    b=baseline_result.get('cases',{});t=target_result.get('cases',{})
    if not any(v=='PASS' for v in b.values()) or any(t.get(k)!='PASS' for k,v in b.items() if v=='PASS'):issue('BASELINE_CASE_NOT_PRESERVED')
    if len(stages)!=len(plan['stages']) or any(x.get('status') not in ('APPROVED_PATCH_APPLIED','APPROVED_NO_PATCH') or x.get('recipe')!=s['recipe'] for x,s in zip(stages,plan['stages'])):issue('RECIPE_STAGE_INCOMPLETE')
    if not all(x.get('provenance')=='SCANNER_CAPTURED_LOCAL' and x.get('completeness')=='CAPTURED_DISCOVERED_MODULE_SCOPE' for x in (source_side,target_side)):issue('GRAPH_NOT_ATTESTED')
    if source_side.get('module_coordinates')!=target_side.get('module_coordinates'):issue('MODULE_SCOPE_CHANGED')
    if boot_versions(target_side)!=[plan['target']]:issue('EXACT_TARGET_VERSION_NOT_OBSERVED')
    if boot_versions(source_side)!=[plan['source']]:issue('SOURCE_VERSION_MISMATCH')
    if graph_identity(source_side)!=plan.get('baseline_graph_sha256'):issue('BASELINE_GRAPH_CHANGED_SINCE_PLAN')
    if not java_check:issue('EFFECTIVE_JAVA_NOT_VERIFIED')
    if preflight_block:issue('PREFLIGHT_BLOCK')
    exception=jackson_exception(jackson_policy,jackson_approval,jackson_reason,current) if jackson_policy else None
    if jackson_policy and jackson_policy['requires_separate_approval'] and not exception:issue('BROAD_JACKSON_COMPATIBILITY_UNAPPROVED')
    for task in manifest['tasks']:
        tid=task['task_id'];response=ledger.get('responses',{}).get(tid);status='UNANSWERED'
        if response:
            d=response['decision'];status='UNRESOLVED' if d in ('BLOCKED','VALIDATION_REQUIRED') else 'PENDING_REVIEW' if not approved else 'CLOSED'
            required=task['test_policy']=='REQUIRED_IF_APPLICABLE' and d!='NOT_APPLICABLE'
            cases=contract['tests'].get(tid,{}).get('cases',[])
            if required and not cases or cases and any(b.get(k)!='PASS' or t.get(k)!='PASS' for k in cases):status='TEST_MISSING_OR_FAILED'
        rows.append({'task_id':tid,'rule_id':task['rule_id'],'module':task['module'],'location':task['location'],'status':status,'response':response})
    if any(x['status']!='CLOSED' for x in rows):issue('TASKS_NOT_CLOSED')
    acceptance=ac.evaluate(manifest,contract,ledger,approved,b,t)
    if not acceptance['complete']:issue('ACCEPTANCE_CASES_NOT_CLOSED')
    return {'acceptance':acceptance,'jackson_compatibility':jackson_policy,'jackson_compatibility_exception':exception,'gate':'PASS_SCOPED' if not issues else 'BLOCKED','issues':issues,'counts':dict(collections.Counter(x['status'] for x in rows)),'tasks':rows,'scope':'Captured Maven module/profile and executed tests only; not production certification'}

def effective_java(project,out,approved,profiles,java_home,expected):
    """Conservative per-discovered-POM check; effective Maven compiler settings, not CI/runtime certification."""
    from module_index import Modules
    project=Path(project);out=Path(out);out.mkdir(parents=True,exist_ok=False);mods=Modules(project);rows=[]
    for i,m in enumerate(mods.report()):
        module=project/m['module_dir'];report=out/f'effective-{i}.xml';log=out/f'effective-{i}.log'
        r=maven(module,['-N','org.apache.maven.plugins:maven-help-plugin:3.5.1:effective-pom','-Doutput='+str(report.resolve())],log,approved,java_home,profiles)
        values=[];packaging=None
        if r['exit_code']==0 and report.is_file():
            root=ET.parse(report).getroot();ns={'m':'http://maven.apache.org/POM/4.0.0'}
            if root.tag.endswith('project'):
                packaging=root.findtext('m:packaging','jar',ns);props=root.find('m:properties',ns)
                if props is not None:
                    for key in ('java.version','maven.compiler.release','maven.compiler.source','maven.compiler.target'):
                        v=props.findtext('m:'+key,None,ns)
                        if v is not None:values.append((key,v.strip()))
                for p in root.findall('m:build/m:plugins/m:plugin',ns)+root.findall('m:build/m:pluginManagement/m:plugins/m:plugin',ns):
                    if p.findtext('m:artifactId','',ns)=='maven-compiler-plugin':
                        for cfg in p.findall('m:configuration',ns)+p.findall('m:executions/m:execution/m:configuration',ns):
                            for key in ('release','source','target','testRelease','testSource','testTarget'):
                                v=cfg.findtext('m:'+key,None,ns)
                                if v is not None:values.append((key,v.strip()))
        # Require observed release/source/target, not just java.version; refuse ambiguous configurations.
        compiler=[v for k,v in values if k!='java.version'];ok=r['exit_code']==0 and packaging is not None and (packaging=='pom' or bool(compiler)) and all(v in (str(expected),'1.'+str(expected)) for _,v in values)
        rows.append({'module':m['module'],'packaging':packaging,'values':values,'pass':ok,'effective_pom_sha256':sha(report) if report.is_file() else None})
    result={'pass':bool(rows) and not mods.errors and all(x['pass'] for x in rows),'modules':rows,'expected':expected};write(out/'effective-java.json',result);return result

def observed_java(java_home,expected):
    java_home=java_home or os.environ.get('JAVA_HOME');java=str(Path(java_home)/'bin/java') if java_home else shutil.which('java')
    if not java:return False
    p=subprocess.run([java,'-version'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,check=False,timeout=15)
    m=re.search(rb'version "(?:1\.)?(\d+)',p.stdout);return p.returncode==0 and m is not None and int(m.group(1))==expected
