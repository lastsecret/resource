"""Independent enterprise dependency policy; not limited to a migration delta.
No POM mutation. Source observations are advisory; the actual target graph is authoritative.
"""
import json
import re
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
POLICY = json.loads((ROOT / 'constraints/mariadb-jdbc-security.json').read_text(encoding='utf8'))
RULE = POLICY['rule_id']
GA = POLICY['artifact']


def numeric(value):
    # Only stable canonical releases are automatically comparable. Do not bless RC/SNAPSHOT/vendor suffixes.
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', value):
        return None
    return tuple(map(int, value.split('.')))


def assess_version(value):
    v = numeric(value)
    if v is None:
        return 'VERSION_UNVERIFIED'
    if v < numeric(POLICY['minimum_version']):
        return 'BELOW_MINIMUM'
    if v in {numeric(x) for x in POLICY['excluded_versions']}:
        return 'KNOWN_UNSAFE_VERSION'
    return 'MEETS_POLICY'


def assess_side(side):
    if not isinstance(side, dict) or not isinstance(side.get('dependencies'), list):
        return {'status': 'NOT_EVALUATED', 'rows': [], 'scope_attested': False}
    rows = []
    for d in side['dependencies']:
        if d.get('ga') != GA:
            continue
        row = {k: d.get(k) for k in ('module', 'ga', 'version', 'scope', 'classifier')}
        row['status'] = assess_version(row['version'])
        if row not in rows:
            rows.append(row)
    attested = side.get('provenance') == 'SCANNER_CAPTURED_LOCAL' and side.get('completeness') == 'CAPTURED_DISCOVERED_MODULE_SCOPE'
    status = ('REMEDIATION_REQUIRED' if any(r['status'] != 'MEETS_POLICY' for r in rows)
              else 'MEETS_POLICY_IN_OBSERVED_SCOPE' if rows else 'NOT_OBSERVED_IN_SCOPE')
    return {'status': status, 'rows': rows, 'scope_attested': attested}


def report(source=None, target=None):
    return {'rule_id': RULE, 'artifact': GA, 'minimum_version': POLICY['minimum_version'],
            'excluded_versions': POLICY['excluded_versions'], 'recommended_version': POLICY['recommended_version'],
            'source': assess_side(source), 'target': assess_side(target), 'scope': POLICY['scope']}


def attach(scan, source=None, target=None):
    result = report(source, target)
    scan['dependency_security'] = result
    findings = scan.setdefault('workflow_findings', [])
    # Aggregate per module across scans; no task for compliant or absent dependencies.
    for side in ('source', 'target'):
        for row in result[side]['rows']:
            if row['status'] == 'MEETS_POLICY':
                continue
            finding = {'rule_id': RULE, 'key': GA, 'module': row['module'], 'side': side,
                       'observed': row, 'required': result['recommended_version'],
                       'knowledge_file': POLICY['knowledge_file'], 'reason': row['status']}
            if finding not in findings:
                findings.append(finding)
    return result


def gate_issues(result):
    target = result['target']
    if target['status'] == 'NOT_EVALUATED':
        return ['MARIADB_JDBC_POLICY_NOT_EVALUATED']
    if target['status'] == 'REMEDIATION_REQUIRED':
        return ['MARIADB_JDBC_SECURITY_POLICY_VIOLATION']
    return []
