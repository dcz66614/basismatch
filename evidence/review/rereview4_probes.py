"""Run from repository root with PYTHONPATH=src .venv/bin/python evidence/review/rereview4_probes.py"""
import json
from pathlib import Path
from hashlib import sha256
from decimal import Decimal as D
from copy import deepcopy
from jsonschema import Draft202012Validator
from basismatch.io import run_audit
from basismatch.models import parse_contract_json

packs = {p.name:p.read_text() for p in Path('.').glob('REVIEW_PACK_*.md')}
n = 0
for line in Path('REVIEW_INDEX.md').read_text().splitlines()[6:]:
    if not line.startswith('| '):
        continue
    name, digest, size, pack = map(str.strip,line.strip('|').split('|'))
    raw = Path(name).read_bytes()
    assert sha256(raw).hexdigest() == digest and raw.decode().rstrip() in packs[pack], name
    n += 1
print('indexed files', n)

def validator(kind):
    return Draft202012Validator(json.loads(Path(f'schemas/basismatch.{kind}.v1.schema.json').read_text()))

wire, output = map(validator, ('contract','report'))
for letter in 'ABCDEFG':
    directory = Path('examples/BM-'+letter)
    csv, contract = [(directory/file).read_text() for file in ('returns.csv','contract.json')]
    result, report, _ = run_audit(csv,contract)
    output.validate(report)
    c = report['cumulative']
    steps = report['waterfall']['steps']
    if steps:
        start = D(c['raw_spread'] or steps[0]['spread_before'])
        for step in steps:
            assert D(step['spread_before']) == start
            start += D(step['effect'])
            assert abs(start-D(step['spread_after'])) <= D('1e-10')
        assert abs(start-D(c['normalized_spread'])) <= D('1e-10')
    if letter == 'A':
        a, doc = csv, json.loads(contract)
        assert list(map(c.get, ('strategy_raw','benchmark_raw','benchmark_normalized','raw_spread','normalized_spread'))) == [
            '0.024060048375','0.019494','0.025585088','0.004566048375','-0.001525039625']
    print(letter,result.verdict,len(steps))

def at(obj,path):
    for key in path:
        obj = obj[key]
    return obj

count = 0
for path in [(),('target',),('series',),('series','strategy'),('series','benchmark')]:
    spec = wire.schema
    for key in path:
        spec = spec['properties'][key]
        if '$ref' in spec:
            spec = wire.schema['$defs'][spec['$ref'].split('/')[-1]]
    for key, field in spec['properties'].items():
        if '$ref' in field:
            field = wire.schema['$defs'][field['$ref'].split('/')[-1]]
        values = [None,'','  ',*field.get('enum',[]),'BAD_ENUM']
        if key in ('currency','base_currency'):
            values += ['USD\n','usd']
        if key == 'reported_cumulative_return':
            values += ['0.01\n','1e-2',0.01,'1%']
        if key in spec.get('required',[]):
            values += [Ellipsis]
        for value in values:
            case = deepcopy(doc)
            parent = at(case,path)
            if value is Ellipsis:
                del parent[key]
            else:
                parent[key] = value
            text = json.dumps(case)
            try:
                parse_contract_json(text)
                accepted = True
            except ValueError:
                accepted = False
            valid = wire.is_valid(case)
            result, report, _ = run_audit(a,text)
            output.validate(report)
            count += 1
            if valid != accepted or value in ('  ',Ellipsis):
                print('.'.join((*path,key)),repr(value),valid,accepted,result.verdict)
print('cases',count)
base = json.dumps(doc)
for text in [base.replace('"schema"', '"schema_version"'),base.replace('"daily"', '"Daily"'),
             '{"extra":1,'+base[1:], '\ufeff'+base]:
    assert run_audit(a,text)[0].verdict == 'INVALID'
for first,last in [('daily','monthly'),('monthly','daily'),('daily','daily')]:
    text = base.replace('"daily"',f'"{first}", "frequency":"{last}"')
    assert run_audit(a,text)[0].verdict == 'INVALID'
for value in ['0.010000000099','0.0100000001','0.010000000101','0.0100000001'+'0'*27+'1']:
    changed = a.replace('benchmark,0.01,','benchmark,'+value+',')
    result = run_audit(changed,base)[0]
    print(value, D(value)>D('0.0100000001'),result.verdict,result.max_reconstruction_error)

# BM-G direct book equations, independent of engine helpers.
import csv as csv_module
from io import StringIO
wealth = dict(strategy=D(1), benchmark=D(1))
for row in csv_module.DictReader(StringIO(csv)):
    factor = (1 + D(row['price_return']) + D(row['gross_dividend_yield'])
              * (1-D(row['withholding_tax_rate'])) - D(row['fee_drag']))
    if row['series_id'] == 'strategy':
        factor = factor * D(row['fx_rate_end']) / D(row['fx_rate_start'])
    wealth[row['series_id']] *= factor
for side in wealth:
    assert abs(wealth[side]-1-D(c[side+'_normalized'])) <= D('1e-10')
for old,new in [('1.08,1.09',',1.09'),('0.003,0.25',',0.25'),
                ('0.003,0.25','0.003,'),('1.09,0.0008','1.09,')]:
    result, _, curve = run_audit(csv.replace(old,new,1),contract)
    print('missing',old,new,result.verdict,result.normalized_spread,curve is None)
for prefix in ['\ufeff',bytes([255]).decode('utf8','surrogateescape')]:
    for pair in [(prefix+a,base),(a,prefix+base)]:
        assert run_audit(*pair)[0].verdict == 'INVALID'
for field in ('label','methodology_url','fx_fixing'):
    obj = deepcopy(doc)
    obj['series']['strategy'][field] = '  '
    text = json.dumps(obj)
    print('blank',field,repr(getattr(parse_contract_json(text).series.strategy,field)))
print('blank label exported', '"label": "  "' in json.dumps(run_audit(a,base.replace('AI Strategy (net TR)','  '))[1]))
