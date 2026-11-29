#!/usr/bin/env python3
"""Compare retrieval of the same synthetic mixed-evidence bundle, optionally against P3."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time
from test_economy import mixed_fixture


def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,help='Path to original P3 gordian CLI');args=p.parse_args()
    versions={'P3.1':Path(__file__).resolve().parents[1]/'gordian'}
    if args.baseline:versions={'P3':args.baseline.resolve(),**versions}
    with tempfile.TemporaryDirectory() as d:
        bundle=Path(d)/'bundle';s,_,_,_,_=mixed_fixture(bundle)
        results={}
        for version,cli in versions.items():
            cases={}
            for mode,budget in (('briefing',2048),('briefing',4096),('evidence',4096),('evidence',8192)):
                command=[sys.executable,str(cli),'context',str(bundle),'--file','alpha/a.rs','--lens','behaviour','--detail',mode,'--max-bytes',str(budget)]
                times=[]
                for _ in range(3):
                    start=time.perf_counter();r=subprocess.run(command,capture_output=True,check=True);times.append(time.perf_counter()-start)
                text=r.stdout.decode();assert len(r.stdout)<=budget
                cases[f'{mode}/{budget}']=dict(bytes=len(r.stdout),median_seconds=round(statistics.median(times),6),sysroot_path_present='sysroot/core/src/option.rs' in text,**json.loads(text.split('Summary: ')[-1]))
            # Same exact filter, same selected evidence, no semantic deferral.
            command=[sys.executable,str(cli),'context',str(bundle),'--file','alpha/a.rs','--symbol',next(e['id'] for e in s['entities'] if e['source']['file']==next(f['id'] for f in s['files'] if f['path']=='workspace/alpha/a.rs') and e['context']==s['contexts'][0]['id']),'--detail','evidence','--max-bytes','16384']
            r=subprocess.run(command,capture_output=True,check=True)
            cases['exact symbol/16384']=dict(bytes=len(r.stdout),**json.loads(r.stdout.decode().split('Summary: ')[-1]))
            results[version]=cases
        print(json.dumps(results,indent=2))

if __name__=='__main__':main()
