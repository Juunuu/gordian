#!/usr/bin/env python3
"""P3 synthetic workload. No native semantic extraction or Bawi claims."""
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
import subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from benchmark_audit import make_bundle
from snapshot import load_bundle
from evidence import Evidence
from graph import project
from analysis import analyse
from audit import discover
from context import context, resolve
from vault import write_vault


def main():
    with tempfile.TemporaryDirectory() as d:
        root=Path(d);bundle=root/'bundle';make_bundle(bundle)
        start=time.perf_counter();s,paths=load_bundle(bundle);load=time.perf_counter()-start
        g=project(s,'behaviour');a=analyse(s,g,paths);audit=discover(s,paths,a,g,budget=1200)
        notes=write_vault(root/'vault',s,g,paths,a,audit=audit)
        i=s['files'][0]['id'];f=s['files'][0]['path'];entity=next(e for e in s['entities'] if e['source']['file']==i)
        note=(root/'vault'/notes[i]).read_bytes()
        modes=[('file briefing (Combined)',dict(files=[f]),{}),
               ('file evidence (Combined)',dict(files=[f]),dict(detail='evidence',budget=8192)),
               ('equivalent Behaviour evidence',dict(files=[f]),dict(detail='evidence',evidence_lens='behaviour',budget=8192)),
               ('source-inclusive Combined',dict(files=[f]),dict(detail='evidence',budget=16384,include_source=True)),
               ('symbol briefing',dict(symbol=entity['id']),{}),
               ('seam briefing',dict(seam=audit['seams'][0]['id'],analysis=a,audit=audit),dict(analysis=a,audit=audit))]
        results={}
        for name,selector,options in modes:
            times=[]
            for _ in range(3):
                start=time.perf_counter();ev=Evidence(s,paths);q=resolve(ev,**selector);out=context(ev,q,g['parameters'],**options);times.append(time.perf_counter()-start)
            results[name]=dict(bytes=len(out),median_seconds=round(statistics.median(times),6),**json.loads(out.decode().split('Summary: ')[-1]))
        # Fresh process, including interpreter startup, bundle validation and source hashes.
        cli=[sys.executable,str(Path(__file__).resolve().parents[1]/'gordian'),'context',str(bundle),'--file',f,'--lens','behaviour']
        times=[];rss=[]
        for _ in range(3):
            timer='/usr/bin/time'
            start=time.perf_counter()
            result=subprocess.run(([timer,'-f','%M'] if Path(timer).exists() else [])+cli,capture_output=True,check=True)
            times.append(time.perf_counter()-start)
            if Path(timer).exists():rss.append(int(result.stderr.strip()))
            assert len(result.stdout)<=4096
        print(json.dumps(dict(files=len(g['nodes']),relationships=len(s['relationships']),behaviour_graph_edges=len(g['edges']),file=f,
            compact_analysis_json_bytes=len(json.dumps(a,separators=(',',':'),ensure_ascii=False).encode()),
            compact_audit_json_bytes=len(json.dumps(audit,separators=(',',':'),ensure_ascii=False).encode()),
            p3_vault_note_bytes=len(note),p3_vault_header_bytes=len(note.split(b'\n## Source\n')[0]),
            bundle_load_seconds=round(load,6),retrieval=results,cli_median_seconds=round(statistics.median(times),6),cli_max_rss_kib=max(rss) if rss else None),indent=2))

if __name__=='__main__':main()
