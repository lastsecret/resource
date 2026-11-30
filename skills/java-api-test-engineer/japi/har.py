"""Convert the HAR emitted by our Schemathesis invocation into frozen requests."""
import base64
from collections import Counter
import json
import re
from urllib.parse import parse_qsl, unquote, urlsplit

from .http_run import SENSITIVE


OMIT_HEADERS = SENSITIVE | {
    'accept-encoding', 'connection', 'content-length', 'expect', 'host', 'keep-alive',
    'proxy-connection', 'te', 'trailer', 'transfer-encoding', 'upgrade', 'user-agent',
    'x-schemathesis-testcaseid',
}
REDACTED = {'[Filtered]', '[REDACTED]'}
HTTP_METHODS = {'GET', 'HEAD', 'OPTIONS', 'POST', 'PUT', 'PATCH', 'DELETE', 'TRACE'}


class HarRequestError(ValueError):
    """An import failure with a fixed diagnostic code and no request data."""


def origin(url):
    return url.scheme, url.hostname, url.port or (443 if url.scheme == 'https' else 80)


def har_case(entry, base, allow_mutation, number):
    source = entry['request']
    method = source['method'].upper()
    if method not in (HTTP_METHODS if allow_mutation else {'GET'}):
        raise HarRequestError('method_not_allowed')

    url = urlsplit(source['url'])
    prefix = base.path.rstrip('/')
    if (origin(url) != origin(base) or url.username is not None or url.fragment
            or not (url.path or '/').startswith(prefix + '/')):
        raise HarRequestError('outside_base_url')
    path = (url.path or '/')[len(prefix):]
    if path.startswith('//') or '..' in path.split('/'):
        raise HarRequestError('unsafe_path')
    query = parse_qsl(url.query, keep_blank_values=True)
    if any(value in REDACTED for _, value in query) or any(marker in unquote(path) for marker in REDACTED):
        raise HarRequestError('redacted_url')

    headers = {}
    omitted_credentials = bool(source.get('cookies'))
    post_data = source.get('postData')
    captured_headers = source.get('headers', [])
    if post_data and post_data.get('mimeType') and not any(
            header['name'].lower() == 'content-type' for header in captured_headers):
        captured_headers = [*captured_headers, {'name': 'content-type', 'value': post_data['mimeType']}]
    for header in captured_headers:
        name, value = header['name'].lower(), header['value']
        if name in SENSITIVE or value in REDACTED:
            omitted_credentials = True
        elif name not in OMIT_HEADERS:
            if not re.fullmatch(r"[!#$%&'*+.^_`|~0-9a-z-]+", name) or not isinstance(value, str):
                raise HarRequestError('invalid_request_header')
            if re.search(r'[\x00-\x08\x0a-\x1f\x7f]', value) or any(ord(c) > 255 for c in value):
                raise HarRequestError('invalid_request_header')
            headers[name] = value

    request = {'method': method, 'path': path, 'query': [], 'headers': headers,
               'body_present': post_data is not None}
    if url.query:
        request['raw_query'] = url.query
    if post_data is not None:
        # --report-preserve-bytes makes Schemathesis encode request postData.text as Base64.
        body_b64 = post_data.get('text')
        if not isinstance(body_b64, str):
            raise HarRequestError('missing_request_body')
        try:
            payload = base64.b64decode(body_b64, validate=True)
        except ValueError as exc:
            raise HarRequestError('invalid_request_body') from exc
        if source.get('bodySize', -1) >= 0 and len(payload) != source['bodySize']:
            raise HarRequestError('invalid_request_body_size')
        request['body_b64'] = body_b64
    elif source.get('bodySize', 0) > 0:
        raise HarRequestError('missing_request_body')

    status = (entry.get('response') or {}).get('status')
    warnings = [{'code': 'EXPLORATORY_INPUT', 'severity': 'warning', 'path': '/request',
                 'message': 'Captured exploration input; review prerequisites and expected behavior'}]
    if omitted_credentials:
        warnings.append({'code': 'HAR_HEADERS_OMITTED', 'severity': 'warning', 'path': '/request/headers',
                         'message': 'Credentials or redacted headers were omitted; supply required headers at replay'})
    return {
        'case_id': f'schemathesis-{number:06d}', 'endpoint_id': f'{method} {path}',
        'kind': 'exploratory', 'origin': 'schemathesis', 'request': request,
        'observed_status': status if isinstance(status, int) and 100 <= status <= 599 else None,
        'expected_status': None, 'intentional_special_values': [], 'quality_confidence': 'low',
        'quality_warnings': warnings, 'blocked_reason': None,
    }


def cases_from_har(path, base_url, allow_mutation):
    document = json.loads(path.read_text(encoding='utf-8'))
    entries = document['log']['entries']
    if not isinstance(entries, list):
        raise ValueError('HAR log.entries must be a list')
    base = urlsplit(base_url)
    cases, skipped = [], Counter()
    for number, entry in enumerate(entries, start=1):
        try:
            cases.append(har_case(entry, base, allow_mutation, number))
        except HarRequestError as exc:
            skipped[str(exc)] += 1
        except (AttributeError, KeyError, TypeError, ValueError):
            skipped['invalid_request'] += 1
    return cases, dict(skipped)
