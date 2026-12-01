import base64
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from urllib.response import addinfourl

import pytest

from japi.cli import command, main_parser
from japi.common import JapiError, load_jsonl, save_jsonl


def test_schema_exploration_uses_the_frozen_case_generator(tmp_path):
    catalog = tmp_path / 'endpoints.json'
    catalog.write_text(json.dumps({'endpoints': [{
        'id': 'GET /items/{id}', 'method': 'GET', 'path': '/items/{id}',
        'parameters': [{'name': 'id', 'in': 'path', 'required': True, 'schema': {'type': 'integer'}}],
        'responses': {'200': {}},
    }]}))
    fixtures = tmp_path / 'fixtures.json'
    fixtures.write_text(json.dumps({'GET /items/{id}:id': 42}))
    parser = main_parser()
    for name, options in [('generate', ['generate']), ('schema', ['explore', '--mode', 'schema'])]:
        assert command(parser.parse_args(options + [
            '--catalog', str(catalog), '--fixtures', str(fixtures), '--output', str(tmp_path / name)
        ])) == 0
    for name in ['cases.jsonl', 'case-quality.json']:
        assert (tmp_path / 'schema' / name).read_bytes() == (tmp_path / 'generate' / name).read_bytes()
    assert load_jsonl(tmp_path / 'schema' / 'cases.jsonl')[0]['request']['path'] == '/items/42'


def test_missing_schemathesis_reports_install_and_verification_commands(tmp_path, monkeypatch):
    monkeypatch.setattr('japi.explore.shutil.which', lambda executable: None)
    output = tmp_path / 'exploration'
    args = main_parser().parse_args(['explore', '--openapi', str(tmp_path / 'openapi.json'),
        '--base-url', 'http://127.0.0.1:8080', '--output', str(output)])

    with pytest.raises(JapiError, match=r'python -m pip install .*st --version'):
        command(args)
    assert not output.exists()


def test_explore_exports_replayable_requests_even_when_schemathesis_fails(tmp_path, monkeypatch):
    base = 'http://127.0.0.1:8080/api'
    payload = b'{"name": "order", "amount": 1.00}'
    entries = [
        {'request': {'method': 'GET', 'url': f'{base}/orders?q=a%20b&tag=1&tag=2&empty=',
                     'headers': [{'name': 'X-Tenant', 'value': 'demo'},
                                 {'name': 'Authorization', 'value': '[Filtered]'},
                                 {'name': 'X-Schemathesis-TestCaseId', 'value': 'volatile-id'}]},
         'response': {'status': 503}},
        {'request': {'method': 'POST', 'url': f'{base}/orders', 'bodySize': len(payload),
                     'postData': {'mimeType': 'application/json', 'text': base64.b64encode(payload).decode()}},
         'response': {'status': 201}},
        {'request': {'method': 'GET', 'url': 'http://example.invalid/api/orders'}},
        {'request': {'method': 'GET', 'url': f'{base}/orders?key=%5BFiltered%5D'}},
    ]
    spec = tmp_path / 'openapi.json'
    spec.write_text('{}')
    out = tmp_path / 'exploration'
    monkeypatch.setattr('japi.explore.shutil.which', lambda executable: executable)

    def run_schemathesis(args, **kwargs):
        assert '--report-preserve-bytes' in args
        assert args[args.index('--mode') + 1] == 'positive'
        archive = Path(args[args.index('--report-har-path') + 1])
        archive.write_text(json.dumps({'log': {'entries': entries}}))
        return SimpleNamespace(returncode=1, stdout='', stderr='')

    monkeypatch.setattr('japi.explore.subprocess.run', run_schemathesis)
    parser = main_parser()
    assert command(parser.parse_args(['explore', '--positive-only', '--openapi', str(spec), '--base-url', base,
                                      '--allow-mutation', '--output', str(out)])) == 4
    summary = json.loads((out / 'summary.json').read_text())
    assert summary['cases_export_status'] == 'exported'
    assert summary['skip_reasons'] == {'outside_base_url': 1, 'redacted_url': 1}
    assert Path(summary['har_file']).is_file()
    cases = load_jsonl(out / 'cases.jsonl')
    assert [case['observed_status'] for case in cases] == [503, 201]
    assert all(case['expected_status'] is None for case in cases)
    assert cases[0]['request']['headers'] == {'x-tenant': 'demo'}

    sent = []

    def send(request, timeout):
        sent.append((request.method, request.full_url, request.data))
        return addinfourl(BytesIO(b'{}'), {}, request.full_url, 200)

    monkeypatch.setattr('japi.http_run.OPENER.open', send)
    first, second = tmp_path / 'first.jsonl', tmp_path / 'second.jsonl'
    save_jsonl(first, cases[:1])
    save_jsonl(second, cases[1:])
    assert command(parser.parse_args(['execute', '--cases', str(first), '--cases', str(second),
        '--base-url', 'http://127.0.0.1:8081/v2', '--allow-mutation', '--output', str(tmp_path / 'run')])) == 0
    assert sent == [
        ('GET', 'http://127.0.0.1:8081/v2/orders?q=a%20b&tag=1&tag=2&empty=', None),
        ('POST', 'http://127.0.0.1:8081/v2/orders', payload),
    ]


def test_explore_does_not_export_stale_cases_when_har_is_missing(tmp_path, monkeypatch):
    spec = tmp_path / 'openapi.json'
    spec.write_text('{}')
    cases = tmp_path / 'cases.jsonl'
    cases.write_text('{"case_id":"previous-run"}\n')
    monkeypatch.setattr('japi.explore.shutil.which', lambda executable: executable)
    monkeypatch.setattr('japi.explore.subprocess.run', lambda *a, **kw:
                        SimpleNamespace(returncode=1, stdout='', stderr=''))
    args = main_parser().parse_args(['explore', '--openapi', str(spec),
        '--base-url', 'http://127.0.0.1:8080', '--output', str(tmp_path)])
    assert command(args) == 4
    assert load_jsonl(cases) == []
    assert json.loads((tmp_path / 'summary.json').read_text())['cases_export_status'] == 'missing_har'
