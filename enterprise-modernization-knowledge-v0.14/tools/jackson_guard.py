"""Conservative local candidate policy, not a runtime effective-config resolver."""
import re, hashlib
from pathlib import Path
from project_scanner import parse_properties, parse_yaml
from declarative import mask_java

KEY='springjacksonusejackson2defaults'
TOKEN=re.compile(r'spring[._-]jackson[._-]use[._-]?jackson2[._-]?defaults',re.I)
CALL=re.compile(r'\bconfigureForJackson2\s*\(|::\s*configureForJackson2\b')

def normal(key):return re.sub(r'[^a-z0-9]','',key.lower())
def active(value):return str(value).strip().strip('"\'').lower() not in ('false','off','no','0')
def test_path(rel):return '/src/test/' in '/'+rel or '/src/it/' in '/'+rel

def inspect(path,rel):
    if test_path(rel) or not path.is_file():return []
    ext=path.suffix.lower();name=path.name.lower()
    if ext not in ('.java','.kt','.groovy','.properties','.yaml','.yml','.json','.xml','.sh','.bat','.ps1','.cmd','.env','.conf','.toml') and not name.startswith(('dockerfile','.env','jenkinsfile')):return []
    raw=path.read_text(encoding='utf-8-sig',errors='replace');hits=set()
    if ext in ('.java','.kt','.groovy'):
        if CALL.search(mask_java(raw)):hits.add('BROAD_BUILDER_CALL_CANDIDATE')
        if TOKEN.search(raw):hits.add('PROGRAMMATIC_PROPERTY_CANDIDATE')
    elif ext in ('.properties','.yaml','.yml'):
        entries,warnings=(parse_properties(path) if ext=='.properties' else parse_yaml(path))
        for x in entries:
            if normal(x['key'])==KEY and active(x['value']):hits.add('BROAD_PROPERTY_ENABLED_OR_UNRESOLVED')
            # Deployment env-name entries and string arguments are candidates, not proven effective values.
            if normal(x['key'])!=KEY and (TOKEN.search(x['key']) or TOKEN.search(str(x['value']))):hits.add('DEPLOYMENT_PROPERTY_CANDIDATE')
        if ext in ('.yaml','.yml') and re.search(r'(?im)^\s*(?:-\s*)?name\s*:\s*[\"\']?spring[._-]jackson[._-]use[._-]?jackson2[._-]?defaults\b',raw):hits.add('DEPLOYMENT_ENV_NAME_CANDIDATE')
        if not entries and warnings and re.search(r'use[-_.]?jackson2[-_.]?defaults',raw,re.I):hits.add('UNPARSED_COMPAT_PROPERTY_CANDIDATE')
    else:
        if TOKEN.search(raw):hits.add('DEPLOYMENT_PROPERTY_CANDIDATE')
    return sorted(hits)

def compare(before,after,paths):
    """Require review for broad candidates in new/changed production files; grandfather identical files.
    File-level conservatism avoids losing profile/usage changes when token counts do not change.
    """
    rows=[];existing=[]
    for rel in sorted(set(paths)):
        a=Path(before)/rel;b=Path(after)/rel
        hits=inspect(b,rel)
        if not hits:continue
        same=a.is_file() and hashlib.sha256(a.read_bytes()).digest()==hashlib.sha256(b.read_bytes()).digest()
        row={'path':rel,'candidates':hits}
        (existing if same else rows).append(row)
    return {'requires_separate_approval':bool(rows),'findings':rows,'unchanged_candidates':existing,'scope':'Lexical/structured local project candidates; not runtime effective configuration or external profiles.'}
