"""Deterministic HTTP replay with bounded response capture and no redirect following."""
from __future__ import annotations
import base64
from copy import deepcopy
from .cases import validate_case
import hashlib
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPHandler, HTTPSHandler, ProxyHandler, HTTPRedirectHandler
from .common import JapiError, normalize_url

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

OPENER = build_opener(ProxyHandler({}), HTTPHandler(), HTTPSHandler(), NoRedirect())
SENSITIVE={'authorization','proxy-authorization','cookie','set-cookie','x-api-key'}


def parse_headers(headers, headers_file=None):
    values = {}
    if headers_file is not None:
        try:
            document = json.loads(Path(headers_file).read_text(encoding='utf-8'))
        except ValueError as exc:
            raise JapiError('--headers-file must contain valid UTF-8 JSON') from exc
        if not isinstance(document, dict) or not all(isinstance(value, str) for value in document.values()):
            raise JapiError('--headers-file must contain a JSON object with string values')
        values.update((name.lower(), value) for name, value in document.items())
    for assignment in headers or []:
        if '=' not in assignment:raise JapiError('Header must use NAME=value or NAME=env:VAR')
        name,value=assignment.split('=',1)
        values[name.lower()] = value

    for name, value in values.items():
        if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]+", name):
            raise JapiError('Invalid header name')
        if value.startswith('env:'):
            env=value[4:]
            if env not in os.environ:raise JapiError(f'Missing environment variable: {env}')
            value=os.environ[env]
        if re.search(r'[\x00-\x08\x0a-\x1f\x7f]', value) or any(ord(char) > 255 for char in value):
            raise JapiError(f'Invalid character in value for header {name}')
        values[name] = value
    return values


def redact_headers(headers):
    return {k:('[REDACTED]' if k.lower() in SENSITIVE else v) for k,v in headers.items()}


def request_one(case, base_url, extra_headers=None, timeout=10, max_bytes=2_000_000, *, response_headers=()):
    req=case.get('request',{})
    method=req.get('method','GET').upper()
    path=req.get('path','/')
    if not isinstance(path,str) or not path.startswith('/') or path.startswith('//') or '..' in path.split('/'):
        raise JapiError(f'Unsafe request path in {case.get("case_id")}: {path}')
    query=[]
    for item in req.get('query',[]):
        v=item.get('value','')
        if isinstance(v,list):query.extend((item['name'],x) for x in v)
        else:query.append((item['name'],v))
    url=base_url.rstrip('/')+path
    query_string = req.get('raw_query', urlencode(query, doseq=True))
    if query_string:url+=('?' if '?' not in url else '&')+query_string
    headers = {name.lower(): value for name, value in req.get('headers', {}).items()}
    headers.update((name.lower(), value) for name, value in (extra_headers or {}).items())
    payload=None
    if req.get('body_present',False):
        if 'body_b64' in req:
            payload = base64.b64decode(req['body_b64'], validate=True)
        else:
            payload=json.dumps(req.get('body'),ensure_ascii=False,separators=(',',':')).encode('utf-8')
            headers.setdefault('content-type','application/json')
    start=time.perf_counter()
    result={'case_id':case.get('case_id'),'endpoint_id':case.get('endpoint_id'),
        'request_method':method,'request_path':path,'quality_confidence':case.get('quality_confidence','unknown'),
        'quality_warnings':case.get('quality_warnings',[]),'expected_status':case.get('expected_status')}
    try:
        request=Request(url,data=payload,headers=headers,method=method)
        try:
            response=OPENER.open(request,timeout=timeout)
        except HTTPError as e:
            response=e
        with response:
            body=response.read(max_bytes+1)
            truncated=len(body)>max_bytes
            if truncated:body=body[:max_bytes]
            status=response.status if hasattr(response,'status') else response.code
            captured={'content-type':response.headers.get('Content-Type','')}
            for name in response_headers:
                values=response.headers.get_all(name)
                if name.lower() not in SENSITIVE and values:
                    captured[name.lower()]=', '.join(values)
            result.update(status=status,headers=captured,
                body_b64=base64.b64encode(body).decode('ascii'), body_sha256=hashlib.sha256(body).hexdigest(),
                body_truncated=truncated,response_size_captured=len(body),
                status_matches_spec=status in case['expected_status'] if case.get('expected_status') else None,
                error='response_body_exceeds_limit' if truncated else None)
    except (URLError, OSError, HTTPException, UnicodeError) as e:
        result.update(status=None,headers={},body_b64='',body_sha256=None,body_truncated=False,
                      response_size_captured=0,status_matches_spec=None,error=str(e)[:500])
    result['elapsed_ms']=round((time.perf_counter()-start)*1000,2)
    return result


def execute(cases,base_url,allow_remote=False,allow_mutation=False,headers=None,timeout=10,max_bytes=2_000_000,allow_low=True,*,response_headers=()):
    base=normalize_url(base_url,allow_remote=allow_remote)
    if timeout<=0 or max_bytes<1024:raise JapiError('timeout must be >0 and max_bytes >=1024')
    results=[]
    for raw_case in cases:
        c=validate_case(deepcopy(raw_case))
        if c.get('blocked_reason'):
            results.append({'case_id':c.get('case_id'),'endpoint_id':c.get('endpoint_id'),'status':None,
                'error':'blocked: '+c['blocked_reason'],'quality_warnings':c.get('quality_warnings',[]),
                'quality_confidence':c.get('quality_confidence'),'body_b64':'','headers':{}})
            continue
        if not allow_low and c.get('quality_confidence') in ('low','unknown'):
            results.append({'case_id':c.get('case_id'),'endpoint_id':c.get('endpoint_id'),
                'status':None,'error':'blocked: low confidence','quality_warnings':c.get('quality_warnings',[]),'quality_confidence':c.get('quality_confidence'),'body_b64':'','headers':{}})
            continue
        if c['request']['method'].upper() not in ('GET','HEAD','OPTIONS') and not allow_mutation:
            results.append({'case_id':c.get('case_id'),'endpoint_id':c.get('endpoint_id'),
                'status':None,'error':'blocked: requires --allow-mutation','quality_warnings':c.get('quality_warnings',[]),'quality_confidence':c.get('quality_confidence'),'body_b64':'','headers':{}})
            continue
        results.append(request_one(c,base,headers,timeout,max_bytes,response_headers=response_headers))
    return results


def run_summary(results):
    return {'total':len(results),'completed':sum(r.get('status') is not None for r in results),
       'errors':sum(bool(r.get('error')) for r in results),
       'spec_mismatches':sum(r.get('status_matches_spec') is False for r in results),
       'low_confidence':sum(r.get('quality_confidence')=='low' for r in results)}
