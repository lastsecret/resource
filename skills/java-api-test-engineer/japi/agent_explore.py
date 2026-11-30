"""Hand endpoint research to the host agent and collect the returned candidates."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.parse import quote

from .cases import validate_case
from .common import JapiError, save_json, save_jsonl
from .http_run import SENSITIVE


PATH_PARAM = re.compile(r'\{([^{}]+)\}')
HEADER_NAME = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")
RUNTIME_HEADERS = SENSITIVE | {'host', 'content-length', 'transfer-encoding', 'connection', 'upgrade'}


def fingerprint(value):
    encoded = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False).encode('ascii')
    return hashlib.sha256(encoded).hexdigest()[:24]


def mapping(data, field):
    value = data.get(field, {})
    if not isinstance(value, dict):
        raise ValueError(f'{field} must be an object')
    return value


def input_candidate(endpoint, candidate):
    if not isinstance(candidate, dict):
        raise ValueError('Candidate must be an object')
    evidence = candidate.get('evidence')
    if not isinstance(evidence, str) or not evidence.strip():
        raise ValueError('Candidate requires evidence')
    path_values = mapping(candidate, 'path')
    path = endpoint['path']
    if set(PATH_PARAM.findall(path)) != set(path_values):
        raise ValueError('Candidate must supply every path parameter')

    def substitute(match):
        value = path_values[match.group(1)]
        if type(value) not in (str, int, float, bool) or value in ('', '.', '..'):
            raise ValueError('Path parameters must be nonempty scalars')
        return quote(str(value).lower() if isinstance(value, bool) else str(value), safe='')

    path = PATH_PARAM.sub(substitute, path)
    if not path.startswith('/') or path.startswith('//') or '..' in path.split('/') or any(c in path for c in '{}?#'):
        raise ValueError('Invalid endpoint path')
    query = mapping(candidate, 'query')
    headers = {'accept': 'application/json'}
    for name, value in mapping(candidate, 'headers').items():
        if (not HEADER_NAME.fullmatch(name) or name.lower() in RUNTIME_HEADERS
                or not isinstance(value, str)
                or any((ord(c) < 32 and c != '\t') or ord(c) == 127 or ord(c) > 255 for c in value)):
            raise ValueError('Invalid candidate header; provide credentials at execution time')
        headers[name.lower()] = value
    for name, value in query.items():
        values = value if isinstance(value, list) else [value]
        if not name or not all(type(item) in (str, int, float, bool) for item in values):
            raise ValueError('Query values must be scalars or lists of scalars')
    for parameter in endpoint.get('parameters', []):
        if not parameter.get('required'):
            continue
        name, location = parameter.get('name', ''), parameter.get('in')
        if (location == 'query' and (name not in query or query[name] == [])
                or location == 'header' and name.lower() not in headers and name.lower() not in RUNTIME_HEADERS):
            raise ValueError('Candidate is missing a required parameter')

    request = {'method': endpoint['method'], 'path': path, 'headers': headers,
               'query': [{'name': name, 'value': value} for name, value in query.items()],
               'body_present': 'body' in candidate}
    if request['body_present']:
        request['body'] = candidate['body']
        headers.setdefault('content-type', 'application/json')
        media = headers['content-type'].split(';', 1)[0].strip().lower()
        if media != 'application/json' and not media.endswith('+json'):
            raise ValueError('Candidate body requires a JSON content type')
    elif endpoint.get('request_body', {}).get('required'):
        raise ValueError('Candidate is missing a required request body')
    status = candidate.get('expected_status')
    if status is not None and (not isinstance(status, list) or not status
            or any(type(code) is not int or not 100 <= code <= 599 for code in status)):
        raise ValueError('expected_status must be a list of HTTP status codes')
    return validate_case({
        'case_id': f"agent-{fingerprint([endpoint['id'], request, status])}",
        'endpoint_id': endpoint['id'], 'request': request, 'expected_status': status,
        'origin': 'agent', 'kind': 'positive', 'evidence': evidence.strip(),
        'quality_confidence': 'medium', 'quality_warnings': [],
        'intentional_special_values': [], 'blocked_reason': None,
    })


def collect_reply(path, task):
    if not path.is_file():
        return {'status': 'pending', 'returned': False}, []
    try:
        reply = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(reply, dict) or reply.get('task_id') != task['task_id']:
            raise ValueError('Reply must identify the matching task_id')
        status, candidates = reply.get('status'), reply.get('candidates', [])
        if status in ('no_values', 'error'):
            if candidates != [] or not isinstance(reply.get('reason'), str) or not reply['reason'].strip():
                raise ValueError('no_values and error require a reason and no candidates')
            return {'status': status, 'returned': True, 'reason': reply['reason']}, []
        if status != 'found' or not isinstance(candidates, list) or not candidates:
            raise ValueError('Reply must use found with candidates, no_values, or error')
    except (OSError, ValueError) as exc:
        message = str(exc) if type(exc) is ValueError else 'Could not read reply JSON'
        return {'status': 'invalid', 'returned': True, 'reason': message}, []

    cases, errors = {}, []
    for index, candidate in enumerate(candidates, 1):
        try:
            case = input_candidate(task['endpoint'], candidate)
        except (ValueError, UnicodeError) as exc:
            errors.append({'candidate': index, 'reason': str(exc)})
        else:
            cases.setdefault(case['case_id'], case)
    return {'status': 'found' if cases else 'invalid', 'returned': True,
            'cases': len(cases), 'candidate_errors': errors}, list(cases.values())


def explore_with_agents(project, catalog, output, endpoints=()):
    project = Path(project).resolve()
    if not project.is_dir():
        raise JapiError('Agent exploration requires an existing project directory')
    by_id = {ep['id']: ep for ep in catalog.get('endpoints', [])}
    unknown = sorted(set(endpoints) - by_id.keys())
    if unknown:
        raise JapiError(f"Unknown endpoint(s): {', '.join(unknown)}")
    selected = list(dict.fromkeys(endpoints)) if endpoints else sorted(by_id)
    if not selected:
        raise JapiError('Endpoint catalog is empty')

    output = Path(output)
    result_dir = output / 'agent-results'
    result_dir.mkdir(parents=True, exist_ok=True)
    tasks, statuses, cases = [], [], []
    components = fingerprint(catalog.get('components', {}))
    for endpoint_id in selected:
        endpoint = by_id[endpoint_id]
        task_id = fingerprint([str(project), components, endpoint])
        result_file = result_dir / f'{task_id}.json'
        task = {'task_id': task_id, 'endpoint': endpoint, 'result_file': str(result_file.resolve())}
        reply, candidates = collect_reply(result_file, task)
        tasks.append(task)
        statuses.append({'task_id': task_id, 'endpoint_id': endpoint_id, **reply})
        cases.extend(candidates)

    manifest = {'project': str(project), 'tasks': tasks, 'instructions': [
        'Use available tools to find grounded input values likely to return data for your endpoint.',
        'Return coherent request candidates with source or fixture evidence for the values. Keep credentials out of replies.',
        'Write one JSON reply to the assigned result_file. Use found with candidates, or no_values/error with a reason.',
        'Candidate fields: path, query, headers, optional JSON body, optional expected_status, evidence.',
    ]}
    # Publish complete files while the host may still be collecting other replies.
    with TemporaryDirectory(prefix='.agent-explore-', dir=output) as directory:
        temp = Path(directory)
        save_json(temp / 'agent-tasks.json', manifest)
        save_json(temp / 'agent-status.json', {'endpoints': statuses})
        save_jsonl(temp / 'cases.jsonl', cases)
        for file in temp.iterdir():
            file.replace(output / file.name)
    counts = Counter(row['status'] for row in statuses)
    return {'mode': 'agent', 'tasks_file': str(output / 'agent-tasks.json'),
            'status_file': str(output / 'agent-status.json'), 'cases_file': str(output / 'cases.jsonl'),
            'endpoints': len(tasks), 'returned': sum(row['returned'] for row in statuses),
            'statuses': {status: counts[status] for status in ('pending', 'found', 'no_values', 'error', 'invalid')},
            'cases_exported': len(cases)}
