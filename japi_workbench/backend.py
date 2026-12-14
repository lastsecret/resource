"""JSON-lines bridge between the loopback Next.js workbench and japi."""
from __future__ import annotations

import base64
from copy import deepcopy
import json
import math
import re
import sys
from urllib.parse import urlsplit

from japi.cases import validate_case
from japi.common import JapiError, normalize_url
from japi.diff import DEFAULT_POLICY, compare_one, validate_policy
from japi.http_run import SENSITIVE, execute, parse_headers

TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
BLOCKED_HEADERS = {'host', 'content-length', 'transfer-encoding', 'connection', 'upgrade', 'proxy-authorization'}
PREVIEW_BYTES = 8_192


def strict_json(text):
    def invalid_constant(value):
        raise ValueError(f'Invalid JSON number: {value}')
    return json.loads(text, parse_constant=invalid_constant)


def checked_headers(values, label):
    if not isinstance(values, dict):
        raise JapiError(f'{label} must be an object')
    for name, value in values.items():
        if not TOKEN.fullmatch(name) or name.lower() in BLOCKED_HEADERS:
            raise JapiError(f'{label}: unsupported header name {name!r}')
        if not isinstance(value, str) or re.search(r'[\x00-\x08\x0a-\x1f\x7f-\x9f]', value) or any(ord(c) > 255 for c in value):
            raise JapiError(f'{label}: invalid value for {name}')
    return values


def load_cases(source):
    if not isinstance(source, str) or not source.strip():
        raise JapiError('Choose a non-empty cases.jsonl file')
    cases = []
    ids = set()
    for number, line in enumerate(source.removeprefix('\ufeff').split('\n'), 1):
        if not line.strip():
            continue
        label = f'cases.jsonl line {number}'
        try:
            case = strict_json(line)
        except ValueError as exc:
            raise JapiError(f'{label}: {exc}') from exc
        cid = case.get('case_id') if isinstance(case, dict) else None
        if not isinstance(cid, str) or not cid.strip() or cid in ids:
            raise JapiError(f'{label}: each case must have a unique, non-empty case_id')
        req = case.get('request')
        method = req.get('method') if isinstance(req, dict) else None
        path = req.get('path') if isinstance(req, dict) else None
        if not isinstance(method, str) or not TOKEN.fullmatch(method) or method.upper() in ('CONNECT', 'TRACE'):
            raise JapiError(f'{label}: invalid HTTP method')
        if (not isinstance(path, str) or not path.startswith('/') or path.startswith('//')
                or '..' in path.split('/') or re.search(r'[\x00-\x20\x7f\\#]', path)):
            raise JapiError(f'{label}: request.path must be a relative API path beginning with /')
        checked_headers(req.get('headers', {}), label)
        query = req.get('query', [])
        if not isinstance(query, list) or any(
            not isinstance(item, dict) or not isinstance(item.get('name'), str) for item in query
        ):
            raise JapiError(f'{label}: request.query must be an array of name/value entries')
        if 'raw_query' in req and (not isinstance(req['raw_query'], str) or re.search(r'[\x00-\x20\x7f#]', req['raw_query'])):
            raise JapiError(f'{label}: invalid request.raw_query')
        if 'body_present' in req and type(req['body_present']) is not bool:
            raise JapiError(f'{label}: request.body_present must be a boolean')
        if req.get('body_present') and 'body_b64' in req:
            try:
                base64.b64decode(req['body_b64'], validate=True)
            except (ValueError, TypeError) as exc:
                raise JapiError(f'{label}: invalid request.body_b64') from exc
        for key in ('quality_warnings', 'intentional_special_values'):
            values = case.get(key, [])
            if not isinstance(values, list) or any(not isinstance(value, dict) for value in values):
                raise JapiError(f'{label}: {key} must be an array of objects')
        statuses = case.get('expected_status')
        if statuses is not None and (not isinstance(statuses, list) or any(type(status) is not int for status in statuses)):
            raise JapiError(f'{label}: expected_status must be an array of HTTP status codes or null')
        if case.get('blocked_reason') is not None and not isinstance(case['blocked_reason'], str):
            raise JapiError(f'{label}: blocked_reason must be a string or null')
        ids.add(cid)
        cases.append(case)
    if not cases:
        raise JapiError('The file contains no cases')
    return cases


def check_policy_fields(fields, label):
    if not isinstance(fields, dict):
        raise JapiError(f'{label} must be a JSON object')
    for key, value in fields.items():
        if key not in DEFAULT_POLICY:
            raise JapiError(f'{label}: unknown field {key}')
        default = DEFAULT_POLICY[key]
        if key == 'numeric_tolerance':
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                raise JapiError(f'{label}: numeric_tolerance must be a finite non-negative number')
        elif type(value) is not type(default):
            raise JapiError(f'{label}: invalid type for {key}')
        if key == 'ignore_paths' and any(not isinstance(path, str) or not path.startswith('$') for path in value):
            raise JapiError(f'{label}: ignore_paths must contain JSONPaths starting with $')
        if key == 'headers_include' and any(
            not isinstance(name, str) or not TOKEN.fullmatch(name) or name.lower() in SENSITIVE for name in value
        ):
            raise JapiError(f'{label}: headers_include must contain non-sensitive HTTP header names')
        if key == 'path_rules':
            for rule in value:
                if (not isinstance(rule, dict) or not isinstance(rule.get('path'), str)
                        or not rule['path'].startswith('$') or 'path_rules' in rule):
                    raise JapiError(f'{label}: each path rule needs a JSONPath starting with $')
                check_policy_fields({k: v for k, v in rule.items() if k != 'path'}, label)
        if key in ('mode', 'array_order', 'unicode_normalization'):
            validate_policy({key: value})


def case_policies(cases, base, overrides):
    check_policy_fields(base, 'Base rule')
    policy = validate_policy(base)
    if not isinstance(overrides, dict):
        raise JapiError('Case overrides must be an object')
    if overrides.keys() - {case['case_id'] for case in cases}:
        raise JapiError('Case overrides contain IDs absent from this case file')
    policies = {}
    for cid, patch in overrides.items():
        check_policy_fields(patch, f'Override for {cid}')
        # Exact modes cannot use semantic modifiers. An explicit switch to an
        # exact mode starts from its defaults and inherits response header selection.
        if patch.get('mode') in ('raw_exact', 'json_exact'):
            policies[cid] = validate_policy({'headers_include': policy['headers_include'], **patch})
        else:
            policies[cid] = validate_policy({**policy, **patch})
    return policy, policies


def target_url(value):
    if not isinstance(value, str) or not value or re.search(r'[\x00-\x20\x7f\\?#]', value):
        raise JapiError('Both targets need a valid HTTP(S) base URL')
    if '://' not in value:
        value = 'https://' + value
    try:
        parsed = urlsplit(value)
        if parsed.username is not None or parsed.password is not None or parsed.port == 0:
            raise ValueError
    except ValueError as exc:
        raise JapiError('Invalid target host or port') from exc
    return normalize_url(value, allow_remote=True)


def header_sets(rows):
    if not isinstance(rows, list):
        raise JapiError('Headers must be a list')
    scopes = {'both': {}, 'a': {}, 'b': {}}
    for row in rows:
        if not isinstance(row, dict) or row.get('scope') not in scopes:
            raise JapiError('A header scope must be Both, A, or B')
        name, value = row.get('name'), row.get('value')
        if not isinstance(name, str) or not isinstance(value, str):
            raise JapiError('Each header needs a name and value')
        if not name and not value:
            continue
        if row.get('needs_value'):
            raise JapiError(f'Enter the missing value for header {name}')
        checked_headers({name: value}, 'Configured headers')
        scopes[row['scope']][name.lower()] = value
    return {
        side: parse_headers(f'{key}={value}' for key, value in {**scopes['both'], **scopes[side]}.items())
        for side in ('a', 'b')
    }


def case_summary(case):
    request = case['request']
    return {
        'case_id': case['case_id'], 'method': request['method'].upper(), 'path': request['path'],
        'quality_confidence': case.get('quality_confidence', 'unknown'),
        'blocked_reason': case.get('blocked_reason'), 'expected_status': case.get('expected_status'),
    }


def preview(result):
    body = base64.b64decode(result.get('body_b64', ''))
    data = {key: result.get(key) for key in (
        'status', 'headers', 'elapsed_ms', 'error', 'body_sha256', 'body_truncated',
        'response_size_captured', 'status_matches_spec',
    )}
    sample = body[:PREVIEW_BYTES]
    try:
        data['body'] = sample.decode('utf-8', errors='replace') if len(body) > PREVIEW_BYTES else sample.decode('utf-8')
    except UnicodeDecodeError:
        data['body'] = None
    data['preview_truncated'] = len(body) > PREVIEW_BYTES or bool(result.get('body_truncated'))
    return data


def emit(message):
    print(json.dumps(message, allow_nan=False), flush=True)


def main(message):
    cases = load_cases(message['source'])
    if message['action'] == 'inspect':
        emit({'type': 'cases', 'cases': [case_summary(case) for case in cases]})
        return
    policy, policies = case_policies(cases, message['baseRule'], message['overrides'])
    a_url, b_url = (target_url(message['targets'][side]) for side in ('a', 'b'))
    if a_url == b_url:
        raise JapiError('Choose two different target base URLs')
    headers = header_sets(message['headers'])
    # Reject malformed case metadata before the first HTTP request.
    for case in cases:
        validate_case(deepcopy(case))
    options = {'allow_remote': True, 'allow_mutation': message.get('allowMutation') is True}
    emit({'type': 'ready', 'policy': policy, 'overrides': policies, 'targets': {'a': a_url, 'b': b_url}})
    for case in cases:
        current = policies.get(case['case_id'], policy)
        responses = [
            execute([case], url, **options, headers=headers[side], response_headers=current['headers_include'])[0]
            for side, url in (('a', a_url), ('b', b_url))
        ]
        try:
            diff = compare_one(*responses, current)
        except (JapiError, ValueError, OverflowError, RecursionError) as exc:
            diff = {'case_id': case['case_id'], 'outcome': 'inconclusive',
                    'quality_confidence': responses[0].get('quality_confidence'),
                    'quality_warnings': responses[0].get('quality_warnings', []),
                    'differences': [{'path': '$body', 'error': str(exc)}]}
        emit({'type': 'result', 'result': {
            **diff, 'method': case['request']['method'].upper(), 'path': case['request']['path'],
            'a': preview(responses[0]), 'b': preview(responses[1]),
        }})
    emit({'type': 'done'})


if __name__ == '__main__':
    try:
        main(strict_json(sys.stdin.read()))
    except (JapiError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError) as exc:
        emit({'type': 'error', 'error': str(exc) or 'Invalid workbench input'})
