from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import json
from pathlib import Path
from urllib.response import addinfourl

from japi.cli import command, main_parser
from japi.common import load_jsonl


def test_agent_explore_tracks_parallel_replies_and_replays_candidates(tmp_path, monkeypatch):
    catalog = tmp_path / 'endpoints.json'
    catalog.write_text(json.dumps({'endpoints': [
        {'id': 'POST /orders/{id}', 'method': 'POST', 'path': '/orders/{id}',
         'parameters': [{'in': 'query', 'name': 'store', 'required': True}],
         'request_body': {'required': True}},
        {'id': 'GET /orders', 'method': 'GET', 'path': '/orders'},
        {'id': 'GET /orders/{id}', 'method': 'GET', 'path': '/orders/{id}'},
        {'id': 'GET /catalog', 'method': 'GET', 'path': '/catalog'},
    ]}))
    parser = main_parser()
    out = tmp_path / 'agent'
    args = parser.parse_args(['explore', '--mode', 'agent', '--project', str(tmp_path),
                              '--catalog', str(catalog), '--output', str(out),
                              '--endpoint', 'POST /orders/{id}', '--endpoint', 'GET /orders',
                              '--endpoint', 'GET /orders/{id}'])
    assert command(args) == 0
    tasks = json.loads((out / 'agent-tasks.json').read_text())['tasks']
    assert len(tasks) == 3
    assert load_jsonl(out / 'cases.jsonl') == []
    assert json.loads((out / 'summary.json').read_text())['statuses']['pending'] == 3

    def reply(index, **result):
        task = tasks[index]
        Path(task['result_file']).write_text(json.dumps({'task_id': task['task_id'], **result}))

    candidate = {'path': {'id': 'existing order'}, 'query': {'store': 'north'},
                 'body': {'quantity': 2}, 'expected_status': [200],
                 'evidence': 'Order repository integration fixture'}
    with ThreadPoolExecutor(max_workers=2) as agents:
        found = agents.submit(reply, 0, status='found', candidates=[candidate, candidate, {'path': {}}])
        no_values = agents.submit(reply, 1, status='no_values', reason='No available fixture')
        found.result()
        no_values.result()
    assert command(args) == 0
    status = json.loads((out / 'agent-status.json').read_text())['endpoints']
    assert [(row['status'], row['returned']) for row in status] == [
        ('found', True), ('no_values', True), ('pending', False),
    ]
    assert status[0]['candidate_errors'][0]['candidate'] == 3
    cases = load_jsonl(out / 'cases.jsonl')
    assert len(cases) == 1 and cases[0]['evidence'] == candidate['evidence']

    sent = []

    def send(request, timeout):
        sent.append((request.method, request.full_url, json.loads(request.data)))
        return addinfourl(BytesIO(b'{}'), {}, request.full_url, 200)

    monkeypatch.setattr('japi.http_run.OPENER.open', send)
    assert command(parser.parse_args(['execute', '--cases', str(out / 'cases.jsonl'),
        '--base-url', 'http://127.0.0.1:8080', '--allow-mutation', '--output', str(tmp_path / 'run')])) == 0
    assert sent == [('POST', 'http://127.0.0.1:8080/orders/existing%20order?store=north', {'quantity': 2})]

    Path(tasks[2]['result_file']).write_text('{')
    assert command(args) == 0
    summary = json.loads((out / 'summary.json').read_text())
    assert summary['returned'] == 3 and summary['statuses']['invalid'] == 1
    assert load_jsonl(out / 'cases.jsonl') == cases
