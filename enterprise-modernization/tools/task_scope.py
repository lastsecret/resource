"""Rule/module work packages; explicit, reviewed semantic partitions of candidate evidence.
Grouping is not proof that locations share a mapper, datasource or behavior.
"""
import collections
from decision_router import digest
MODEL='rule-module-v1'

def require(ok,msg):
    if not ok: raise ValueError(msg)

def observation_id(tid,obs):
    return 'F-'+digest([tid,{k:v for k,v in obs.items() if k!='finding_id'}])[:24]

def observation_ids(task):
    return sorted({observation_id(task['task_id'],o) for o in task['observations'] if o.get('evidence',{}).get('location') is not None})

def required(manifest):
    return {t['task_id']:set(ids) for t in manifest['tasks'] if len(ids:=observation_ids(t))>1}

def stats(manifest):
    tasks=manifest['tasks'];locations=sum(len({o['evidence']['location'] for o in t['observations'] if o.get('evidence',{}).get('location') is not None}) for t in tasks)
    return {'task_count':len(tasks),'location_count_per_rule_module':locations,'location_observations':sum(len(observation_ids(t)) for t in tasks),'multi_observation_tasks':len(required(manifest)), 'candidate_work_tasks':sum(any(o['status']=='DETECTED' for o in t['observations']) for t in tasks),'review_only_tasks':sum(not any(o['status']=='DETECTED' for o in t['observations']) for t in tasks)}

def template(manifest,contract):
    old=collections.defaultdict(list)
    for r in contract.get('finding_groups',[]):old[r['task_id']].append(r)
    result=[]
    for tid,ids in required(manifest).items():
        rows=old[tid];covered={x for r in rows for x in r['observation_ids']};result.extend(rows)
        if ids-covered:result.append({'task_id':tid,'observation_ids':sorted(ids-covered),'disposition':'BLOCKED','reason':'','tests':[]})
    return result

def validate(manifest,rows,tests,complete=False,previous=None):
    exp=required(manifest);tasks={t['task_id']:t for t in manifest['tasks']};seen=collections.defaultdict(set)
    require(isinstance(rows,list),'finding_groups must be a list')
    for r in rows:
        require(set(r)=={'task_id','observation_ids','disposition','reason','tests'},'Invalid finding group fields')
        tid=r['task_id'];ids=r['observation_ids'];require(tid in exp and isinstance(ids,list) and ids and all(isinstance(i,str) for i in ids),'Invalid finding group')
        s=set(ids);require(len(s)==len(ids) and s<=exp[tid] and not seen[tid]&s,'Unknown or duplicate finding observation');seen[tid].update(s)
        d=r['disposition'];require(d in ('TEST','ASSESSMENT','NOT_APPLICABLE','BLOCKED'),'Invalid group disposition')
        require(isinstance(r['reason'],str) and r['reason'].strip(),'Finding group rationale required')
        refs=r['tests'];require(isinstance(refs,list) and all(isinstance(x,str) for x in refs) and len(refs)==len(set(refs)),'Invalid finding group tests')
        if d=='TEST':require(refs and set(refs)<=set(tests.get(tid,{}).get('cases',[])),'Finding group tests must map to same task')
        else:require(not refs,'Non-test group cannot claim tests')
        if d=='ASSESSMENT':require(tasks[tid]['test_policy']!='REQUIRED_IF_APPLICABLE','Finding group requires paired tests')
        if complete:require(d!='BLOCKED','Finding group unresolved')
    # Existing TEST evidence cannot be waived for any previously mapped observation.
    new={(r['task_id'],i):r for r in rows for i in r['observation_ids']}
    for r in (previous or {}).get('finding_groups',[]):
        for i in r['observation_ids']:
            n=new.get((r['task_id'],i));require(n is not None,'Previous finding group observation omitted')
            if r['disposition']=='TEST':require(n['disposition']=='TEST' and set(r['tests'])<=set(n['tests']),'Previous finding group test removed')
    if complete:require(all(seen[tid]==ids for tid,ids in exp.items()),'Finding group coverage incomplete')
    return rows

def response_template(task,contract):
    return [{'observation_ids':r['observation_ids'],'disposition':r['disposition'],'reason':'','evidence':[]} for r in contract.get('finding_groups',[]) if r['task_id']==task['task_id']]

def validate_response(task,rows,contract,resolve):
    expected={tuple(sorted(r['observation_ids'])):r for r in contract.get('finding_groups',[]) if r['task_id']==task['task_id']};seen=set();out=[]
    require(isinstance(rows,list),'Finding responses must be a list')
    for r in rows:
        require(set(r)=={'observation_ids','disposition','reason','evidence'},'Invalid finding response fields')
        key=tuple(sorted(r['observation_ids']));require(key in expected and key not in seen,'Unknown or duplicate finding response group');seen.add(key)
        require(r['disposition']=='BLOCKED' or r['disposition']==expected[key]['disposition'],'Finding response differs from frozen plan')
        require(isinstance(r['reason'],str) and r['reason'].strip(),'Finding response rationale required')
        require(isinstance(r['evidence'],list) and r['evidence'],'Finding response evidence required')
        out.append({**r,'evidence':resolve(r['evidence'])})
    return out

def missing_reviews(contract,ledger):
    missing=[]
    for r in contract.get('finding_groups',[]):
        rows=ledger.get('responses',{}).get(r['task_id'],{}).get('finding_reviews',[])
        match=[x for x in rows if sorted(x['observation_ids'])==sorted(r['observation_ids'])]
        if len(match)!=1 or match[0]['disposition']!=r['disposition'] or not match[0].get('evidence') or not match[0].get('reason','').strip():missing.append({'task_id':r['task_id'],'observation_ids':r['observation_ids']})
    return missing

def issues(manifest,contract,ledger,baseline,target):
    try:validate(manifest,contract.get('finding_groups',[]),contract.get('tests',{}),True)
    except (ValueError,KeyError,TypeError):return ['FINDING_GROUP_PLAN_INCOMPLETE']
    result=[]
    if missing_reviews(contract,ledger):result.append('FINDING_GROUP_RESPONSE_INCOMPLETE')
    if any(baseline.get(k)!='PASS' or target.get(k)!='PASS' for r in contract.get('finding_groups',[]) for k in r['tests']):result.append('FINDING_GROUP_TEST_MISSING_OR_FAILED')
    return result
