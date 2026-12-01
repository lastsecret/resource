"""Run Schemathesis and freeze the requests captured in its HAR report."""
from __future__ import annotations
from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
from .common import JapiError, normalize_url, save_jsonl
from .har import cases_from_har


def explore(openapi,base_url,output,allow_remote=False,allow_mutation=False,max_time=30,max_failures=10,*,positive_only=False):
    executable=shutil.which('st') or shutil.which('schemathesis')
    if not executable:
        raise JapiError('Schemathesis (st or schemathesis) was not found on PATH. Activate its existing environment, '
                        'or run `python -m pip install schemathesis==4.34.4` inside a Python 3.11+ virtual environment. '
                        'Then check `st --version` and rerun japi in the same environment.')
    if not Path(openapi).is_file():raise JapiError(f'OpenAPI file not found: {openapi}')
    url=normalize_url(base_url,allow_remote)
    out=Path(output);out.mkdir(parents=True,exist_ok=True)
    if os.name!='nt':out.chmod(0o700)
    cases_file = out / 'cases.jsonl'
    with TemporaryDirectory(prefix='.schemathesis-', dir=out) as directory:
        archive = Path(directory) / 'requests.har'
        command=[executable,'run',str(Path(openapi).resolve()),'--url',url,
           '--phases','examples,fuzzing','--max-time',str(max_time),'--max-failures',str(max_failures),
           '--request-timeout','5','--max-redirects','0','--report','junit,har','--report-dir',str(out),
           '--report-har-path',str(archive.resolve()),'--report-preserve-bytes','--output-sanitize','true']
        if not allow_mutation:command+=['--include-method','GET']
        if positive_only:
            command += ['--mode', 'positive']
        try:
            proc=subprocess.run(command,capture_output=True,text=True,timeout=max_time+40,check=False)
        except subprocess.TimeoutExpired as e:
            raise JapiError('Schemathesis process timed out') from e

        cases, skipped = [], {}
        report_path = None
        export_status = 'missing_har'
        if archive.is_file():
            report_path = out / f'{archive.parent.name[1:]}.har'
            archive.replace(report_path)
            try:
                cases, skipped = cases_from_har(report_path, url, allow_mutation)
            except (ValueError, KeyError, TypeError):
                export_status = 'invalid_har'
            else:
                export_status = 'exported' if cases else ('no_replayable_requests' if skipped else 'no_requests')
        temporary_cases = Path(directory) / cases_file.name
        save_jsonl(temporary_cases, cases)
        temporary_cases.replace(cases_file)
    # stdout can include sensitive request payloads: persist locally, never echo into an agent context.
    (out/'schemathesis.log').write_text(proc.stdout[-40000:]+'\n'+proc.stderr[-10000:],encoding='utf-8')
    return {'status':'finished','exit_code':proc.returncode,'report_dir':str(out),
            'har_file':str(report_path) if report_path is not None else None,
            'cases_file':str(cases_file),'cases_export_status':export_status,
            'cases_exported':len(cases),'cases_skipped':sum(skipped.values()),'skip_reasons':skipped,
            'replayable_for_ab':bool(cases)}
