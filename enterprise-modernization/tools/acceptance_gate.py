"""Knowledge acceptance traceability. Specifications are never marked executed globally.
Trusted local operator reviews semantic applicability and assertions; code checks completeness.
"""
from pathlib import Path
import collections
import yaml
from decision_router import digest
ROOT=Path(__file__).resolve().parents[1]
GLOBAL_REFS={None:'SYSTEM-ACCEPTANCE-POLICY','RUNTIME-JAVA-PARAMETERIZED':'SYSTEM-ACCEPTANCE-JAVA'}
# Only scenarios whose expected outcome is an assessment/policy decision, not a
# runtime comparison. Conservative default: everything else requires paired tests.
ASSESSMENT_IDS=frozenset('''T-UTW-01 T-HIB-02 T-HIB-04 T-SB4-04 T-MYB-NEG-NO-MYBATIS T-UNKNOWN-EXTERNAL-CONFIG T-JAVA-03 T-JAVA-04 T-JAVA-07 T-JAVA-08 T-JAVA-09 T-POLICY-01 T-POLICY-02 T-POLICY-03 T-POLICY-04 T-POLICY-05 T-POLICY-06 T-UTW-05 T-UTW-06 T-UTW-07 T-UTW-10 T-UTW-11 T-UTW-12 T-BOOT41-08 T-BOOT41-11 T-JCK3-06 T-JCK3-13 T-DBPOOL-07 T-DBPOOL-08 T-DBPOOL-14 T-BOOT41-03'''.split())

def require(ok,msg):
    if not ok:raise ValueError(msg)

def catalog():
    rows=yaml.safe_load((ROOT/'acceptance-cases.yaml').read_text(encoding='utf8'))['cases']
    require(len({r['id'] for r in rows})==len(rows),'Duplicate acceptance case ID')
    require(ASSESSMENT_IDS <= {r['id'] for r in rows},'Unknown assessment policy case')
    return rows

def specs(rule_id,rows=None):
    return [{**r,'verification_mode':'ASSESSMENT_ALLOWED' if r['id'] in ASSESSMENT_IDS else 'PAIRED_TEST_REQUIRED'} for r in (catalog() if rows is None else rows) if GLOBAL_REFS.get(r['rule_ref'],r['rule_ref'])==rule_id]

def annotate(tasks,include_global=False):
    rows=catalog()
    if include_global:
        for rid in GLOBAL_REFS.values():
            tid='T-'+digest([rid,None,None])[:20]
            tasks.setdefault(tid,{'task_id':tid,'rule_id':rid,'module':None,'location':None,'level':'L4','severity':'HIGH','test_policy':'REVIEW_OR_EXISTING_TEST','knowledge_file':None,'coverage':'GLOBAL_ACCEPTANCE_POLICY','observations':[{'phase':'SESSION','status':'UNKNOWN','applicability':'REVIEW_REQUIRED','evidence':{}}]})
    for task in tasks.values():
        task['acceptance_cases']=specs(task['rule_id'],rows)
    return tasks

def expected(manifest):
    rows=catalog(); result={}
    for task in manifest['tasks']:
        cases=specs(task['rule_id'],rows)
        require(task.get('acceptance_cases')==cases,'Stale or missing acceptance specifications: '+task['task_id'])
        for case in cases:result[task['task_id'],case['id']]=case
    return result

def index(rows):
    require(isinstance(rows,list),'Acceptance rows must be a list')
    result={}
    for r in rows:
        key=r['task_id'],r['case_id'];require(key not in result,'Duplicate acceptance mapping: '+str(key));result[key]=r
    return result

def template(manifest,contract):
    old=index(contract.get('acceptance',[]))
    return [old.get(key,{'task_id':key[0],'case_id':key[1],'disposition':'BLOCKED','reason':'','tests':[]}) for key in expected(manifest)]

def freeze(manifest,proposed,tests,previous):
    exp=expected(manifest); entries=index(proposed)
    for key,r in entries.items():
        require(key in exp,'Unknown acceptance mapping: '+str(key))
        require(set(r)=={'task_id','case_id','disposition','reason','tests'},'Unexpected acceptance mapping fields')
        d=r['disposition'];ids=r['tests'];require(d in ('TEST','ASSESSMENT','NOT_APPLICABLE','BLOCKED'),'Invalid acceptance disposition')
        require(isinstance(r['reason'],str) and r['reason'].strip(),'Acceptance rationale required')
        require(isinstance(ids,list) and all(isinstance(x,str) for x in ids) and len(ids)==len(set(ids)),'Invalid acceptance test IDs')
        if d=='TEST':require(ids and set(ids)<=set(tests.get(key[0],{}).get('cases',[])),'Acceptance tests must map to same frozen task')
        else:require(not ids,'Non-test disposition cannot claim tests')
        if d=='ASSESSMENT':require(exp[key]['verification_mode']=='ASSESSMENT_ALLOWED','Paired test required for '+key[1])
    for key,r in index((previous or {}).get('acceptance',[])).items():
        require(key in entries,'Previous acceptance case omitted')
        if r['disposition']=='TEST':require(entries[key]['disposition']=='TEST' and set(r['tests'])<=set(entries[key]['tests']),'Previously mapped acceptance test removed')
    return list(entries.values())

def pre_rewrite(manifest,contract,baseline):
    exp=expected(manifest);entries=index(contract.get('acceptance',[]))
    freeze(manifest,list(entries.values()),contract['tests'],None)
    require(set(entries)==set(exp),'Acceptance plan incomplete before Rewrite')
    require(all(r['disposition']!='BLOCKED' for r in entries.values()),'Acceptance plan contains unresolved cases before Rewrite')
    require(all(baseline.get('cases',{}).get(k)=='PASS' for r in entries.values() for k in r['tests']),'Acceptance baseline tests not passed')

def response_template(task,contract):
    entries=index(contract.get('acceptance',[]));tid=task['task_id']
    return [{'case_id':c['id'],'disposition':entries.get((tid,c['id']),{}).get('disposition','BLOCKED'),'reason':'','evidence':[]} for c in task['acceptance_cases']]

def validate_response(task,response,contract,resolve_refs):
    tid=task['task_id'];spec={c['id']:c for c in task['acceptance_cases']};plan=index(contract.get('acceptance',[]));seen=set();out=[]
    rows=response.get('acceptance',[]);require(isinstance(rows,list),'Acceptance responses must be a list')
    for r in rows:
        cid=r['case_id'];key=tid,cid;require(cid in spec and cid not in seen,'Unknown or duplicate acceptance response');seen.add(cid)
        require(r['disposition'] in ('TEST','ASSESSMENT','NOT_APPLICABLE','BLOCKED'),'Invalid acceptance response disposition')
        require(r['disposition']=='BLOCKED' or (key in plan and r['disposition']==plan[key]['disposition']),'Acceptance response differs from frozen plan')
        require(isinstance(r.get('reason'),str) and r['reason'].strip(),'Acceptance response rationale required')
        require(isinstance(r.get('evidence'),list) and r['evidence'],'Case-specific evidence required')
        out.append({'case_id':cid,'disposition':r['disposition'],'reason':r['reason'],'evidence':resolve_refs(r['evidence'])})
    return out

def evaluate(manifest,contract,ledger,approved,baseline,target):
    exp=expected(manifest);entries=index(contract.get('acceptance',[]))
    freeze(manifest,list(entries.values()),contract.get('tests',{}),None)
    rows=[]
    for key,c in exp.items():
        tid,cid=key;p=entries.get(key);parent=ledger.get('responses',{}).get(tid,{})
        rr=[r for r in parent.get('acceptance',[]) if r['case_id']==cid];r=rr[0] if len(rr)==1 else None
        status='MISSING'
        if p and r:
            d=r['disposition'];status='BLOCKED'
            if d==p['disposition'] and d!='BLOCKED' and r.get('evidence') and str(r.get('reason','')).strip():
                if d=='TEST' and (not p['tests'] or any(baseline.get(k)!='PASS' or target.get(k)!='PASS' for k in p['tests'])):status='TEST_MISSING_OR_FAILED'
                elif not approved:status='PENDING_REVIEW'
                else:status={'TEST':'PASS_PAIRED_TEST','ASSESSMENT':'REVIEWED_ASSESSMENT','NOT_APPLICABLE':'REVIEWED_NOT_APPLICABLE'}[d]
        rows.append({'task_id':tid,'case_id':cid,'rule_id':next(t['rule_id'] for t in manifest['tasks'] if t['task_id']==tid),'status':status,'plan':p,'response':r})
    counts=dict(collections.Counter(r['status'] for r in rows));closed={'PASS_PAIRED_TEST','REVIEWED_ASSESSMENT','REVIEWED_NOT_APPLICABLE'}
    missing_rules=sorted(t['rule_id'] for t in manifest['tasks'] if not t['acceptance_cases'] and not t['rule_id'].startswith('SYSTEM-'))
    return {'counts':counts,'total_task_case_pairs':len(rows),'distinct_case_ids':len({r['case_id'] for r in rows}),'closed':sum(r['status'] in closed for r in rows),'closure_rate_percent':round(100*sum(r['status'] in closed for r in rows)/len(rows),2) if rows else None,'complete':all(r['status'] in closed for r in rows),'rules_without_cases':sorted(set(missing_rules)),'cases':rows,'scope':'Session task/case mappings; not global knowledge acceptance execution'}
