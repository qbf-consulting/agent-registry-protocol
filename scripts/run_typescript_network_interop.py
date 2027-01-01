#!/usr/bin/env python3
from __future__ import annotations
import json, os, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path
from authority_http_contract_diagnostic import canonical_observations, observe
from research_composite_experiment import run as composite_experiment

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts/typescript/network-interoperability-report.json'

def port():
    s=socket.socket(); s.bind(('127.0.0.1',0)); p=s.getsockname()[1]; s.close(); return p

def request(base,path,method='GET',payload=None):
    data=payload if isinstance(payload, bytes) else (None if payload is None else json.dumps(payload).encode())
    req=urllib.request.Request(base+path,data=data,method=method,headers={'content-type':'application/json'})
    try:
        with urllib.request.urlopen(req,timeout=5) as r: return r.status,json.load(r)
    except urllib.error.HTTPError as error:
        if not isinstance(payload, bytes): raise
        return error.code, json.load(error)

def wait(base):
    for _ in range(50):
        try:
            if request(base,'/health')[0]==200:return
        except Exception: pass
        time.sleep(.1)
    raise RuntimeError(f'server did not become ready: {base}')

def main():
    py_port,ts_port=port(),port()
    py=f'http://127.0.0.1:{py_port}'; ts=f'http://127.0.0.1:{ts_port}'
    env=os.environ.copy(); env['PYTHONPATH']=str(ROOT)
    py_proc=subprocess.Popen([sys.executable,'-m','uvicorn','reference.app:app','--host','127.0.0.1','--port',str(py_port),'--log-level','warning'],cwd=ROOT,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    ts_env=env.copy(); ts_env['ARPA_TS_PORT']=str(ts_port)
    ts_proc=subprocess.Popen(['node','typescript/dist/src/server.js'],cwd=ROOT,env=ts_env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    checks=[]
    try:
        wait(py); wait(ts)
        checks.append({'name':'both-services-healthy','passed':True})
        core=json.load(open(ROOT/'examples/valid/agent-core.json'))
        desc=json.load(open(ROOT/'examples/valid/agent-description-reference.json'))
        # Seed both runtimes through their public HTTP contract.
        for base in (py,ts):
            request(base,'/agents','POST',core)
            request(base,'/records','POST',desc)
        py_list=request(py,'/agents')[1]; ts_list=request(ts,'/agents')[1]
        checks.append({'name':'a2a-discovery-non-authority','passed':bool(py_list['items'] and ts_list['items']) and py_list['items'][0]['authority_implication'] is False and ts_list['items'][0]['authority_implication'] is False})
        checks.append({'name':'canonical-resolution-over-http','passed':request(py,'/agents/'+urllib.parse.quote(core['agent_id'],safe=''))[1]['agent']['record_id']==request(ts,'/agents/'+urllib.parse.quote(core['agent_id'],safe=''))[1]['agent']['record_id']})
        # Actual write and read routes: a rejected mutation must leave the issued core intact.
        for runtime,base in (('python',py),('typescript',ts)):
            aid='agentreg:boundary:issued'; other='agentreg:boundary:other'
            issued=dict(core,record_id='boundary-core',agent_id=aid,subject=aid)
            def post(path,record):
                return request(base,path,'POST',json.dumps(record).encode())
            first=post('/agents',issued)[0]
            outcomes=[]
            for path,record,expected in (
                ('/records',dict(issued,agent_id=other,subject=other),409),
                ('/records',dict(issued,record_id='boundary-duplicate'),409),
                ('/records',dict(issued,record_type='status'),409),
                ('/agents',dict(issued,agent_id=other,subject=other),409),
                ('/agents',issued,409),
                ('/records',dict(issued,record_id='boundary-mismatch',subject=other),422),
                ('/agents',dict(issued,record_id='boundary-noncore',record_type='status'),422),
            ):
                status,result=post(path,record)
                outcomes.append({'path':path,'expected':expected,'status':status,
                    'passed':status==expected and (expected!=409 or result.get('code')=='ARPA-STATE-TRANSITION-INVALID')})
            original=request(base,'/agents/'+urllib.parse.quote(aid,safe=''),'GET',b'')
            missing=request(base,'/agents/'+urllib.parse.quote(other,safe=''),'GET',b'')
            fresh=dict(issued,record_id='boundary-fresh',agent_id=other,subject=other)
            accepted=post('/records',fresh)[0]
            resolved=request(base,'/agents/'+urllib.parse.quote(other,safe=''),'GET',b'')
            preserved=original[0]==200 and original[1].get('agent')==issued
            checks.append({'name':'core-non-reassignment-'+runtime,'outcomes':outcomes,
                'original_preserved':preserved,'replacement_absent_before_valid_registration':missing[0]==404,
                'fresh_registration_resolved':accepted==201 and resolved[0]==200 and resolved[1].get('agent')==fresh,
                'passed':first==201 and all(o['passed'] for o in outcomes) and preserved and missing[0]==404
                    and accepted==201 and resolved[0]==200 and resolved[1].get('agent')==fresh})
        # A local status record is not proof of complete or verified history.
        for runtime,base in (('python',py),('typescript',ts)):
            aid='agentreg:boundary:unverified-history'
            status_record={'record_id':'boundary-history-status','record_type':'status',
                'agent_id':aid,'subject':aid,'issued_at':'2026-07-15T00:00:00Z',
                'effective_from':'2026-07-15T00:00:00Z','effective_until':None,'status':'active'}
            seeded=request(base,'/records','POST',status_record)[0]
            path='/agents/'+urllib.parse.quote(aid,safe='')+'/historical-resolution?at=2026-07-16T00%3A00%3A00Z'
            code,historical=request(base,path,'GET',b'')
            cutoffs=[request(base,path+'&'+name+'=2026-07-16T00%3A00%3A00Z','GET',b'')
                     for name in ('evidence_as_of','history_complete_through')]
            missing=request(base,path.replace('2026-07-16','2026-07-14'),'GET',b'')
            checks.append({'name':'history-claim-containment-'+runtime,'status':code,
                'reconstruction':historical.get('reconstruction_status'),
                'integrity':historical.get('evidence',{}).get('integrity_status'),
                'cutoff_statuses':[c[0] for c in cutoffs],'missing_evidence_status':missing[0],
                'passed':seeded==201 and code==200 and historical.get('reconstruction_status')=='indeterminate'
                    and historical.get('historical_effect')=='indeterminate'
                    and historical.get('retention',{}).get('status')=='indeterminate'
                    and historical.get('evidence',{}).get('integrity_status')=='not_available'
                    and bool(historical.get('warnings'))
                    and all(c[0]==422 and c[1].get('code')=='ARPA-HISTORICAL-CUTOFF-UNSUPPORTED' for c in cutoffs)
                    and missing[0]==409})
        vector=json.load(open(ROOT/'conformance/test-vectors/TV-B-01-allow-in-scope.json'))
        py_dec=request(py,'/authority/evaluate','POST',vector['input'])[1]
        ts_dec=request(ts,'/authority/evaluate','POST',vector['input'])[1]
        checks.append({'name':'authority-decision-over-http','passed':py_dec['decision']==ts_dec['decision']==vector['expected_outcome'],'python':py_dec['decision'],'typescript':ts_dec['decision']})
        checks.append({'name':'decision-receipts-over-http','passed':py_dec['decision_receipt']['record_type']=='decision-receipt' and ts_dec['decision_receipt']['record_type']=='decision-receipt'})
        # Exercise all six normative half-open interval vectors through both HTTP services.
        for name in ('TV-C-04-allow-at-start.json', 'TV-C-05-allow-before-expiry.json', 'TV-C-06-deny-at-expiry.json', 'TV-C-07-deny-after-expiry.json', 'TV-C-08-allow-null-expiry.json', 'TV-C-09-deny-before-start.json'):
            with (ROOT/'conformance/test-vectors'/name).open() as source:
                boundary=json.load(source)
            expected=boundary['expected_outcome']
            observations={}
            for runtime,base in (('python',py),('typescript',ts)):
                status,response=request(base,'/authority/evaluate','POST',boundary['input'])
                receipt=response['decision_receipt']
                observations[runtime]={
                    'status':status,'decision':response['decision'],
                    'receipt_decision':receipt['decision'],
                    'receipt_consistent':receipt['record_type']=='decision-receipt' and
                        receipt['decision']==response['decision'] and receipt['reason_codes']==response['reason_codes']
                }
            checks.append({'name':'authority-interval-http-'+boundary['vector_id'],
                'expected':expected,**observations,
                'passed':all(o['status']==200 and o['decision']==expected and o['receipt_consistent']
                             for o in observations.values())})
        canonical_contract=canonical_observations(request, (('python',py),('typescript',ts)))
        research_composite=composite_experiment(request, (('python',py),('typescript',ts)))
        contract_diagnostic=observe(request, (('python',py),('typescript',ts)), vector['input'])
        client_env=env.copy(); client_env['ARPA_PY_URL']=py; client_env['ARPA_TS_URL']=ts
        client=subprocess.run(['node','typescript/dist/src/network-client-check.js'],cwd=ROOT,env=client_env,text=True,capture_output=True,check=False)
        try: client_result=json.loads(client.stdout.strip().splitlines()[-1])
        except Exception: client_result={}
        checks.append({'name':'typescript-client-to-python-registry','passed':client.returncode==0 and client_result.get('typescript_client_to_python') is True})
        checks.append({'name':'typescript-client-to-typescript-registry','passed':client.returncode==0 and client_result.get('typescript_client_to_typescript') is True})
    finally:
        for proc in (py_proc,ts_proc):
            proc.terminate()
        for proc in (py_proc,ts_proc):
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill()
    report={
      'report_type':'arpa-typescript-network-interoperability-report',
      'arpa_baseline':'0.9.4','typescript_implementation_version':'0.3.0',
      'transport':'HTTP loopback','checks':checks,
      'authority_http_contract_diagnostic':contract_diagnostic,
      'canonical_authority_http_contract':canonical_contract,
      'research_composite_experiment':research_composite,
      'summary':{'total':len(checks),'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks)},
      'assurance_boundary':['Both services are repository-controlled implementations.','Loopback HTTP interoperability is implementation evidence, not external certification or organisational independence.','Production persistence, key custody, cryptographic proof verification and federation remain outside this harness.']
    }
    ART.parent.mkdir(parents=True,exist_ok=True); ART.write_text(json.dumps(report,indent=2)+'\n')
    print(f"TypeScript network interoperability: {report['summary']['passed']}/{report['summary']['total']} checks passed")
    print('Composite research experiment:', len(research_composite['results']), 'cases passed')
    print('Canonical authority HTTP contract:', json.dumps(canonical_contract['summary'], sort_keys=True))
    print('Legacy authority HTTP schema diagnostic:', json.dumps(contract_diagnostic['summary'], sort_keys=True))
    return 1 if report['summary']['failed'] else 0
if __name__=='__main__': raise SystemExit(main())
