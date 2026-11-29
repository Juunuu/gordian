#!/usr/bin/env python3
"""P4 synthetic benchmark: 500 files, remove and replace selected directed pairs."""
import copy
import json
import resource
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from benchmark_audit import make_bundle
from snapshot import load_bundle, write_json, digest
from compare import compare, briefing


def main():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td); make_bundle(root/'before'); a,ap=load_bundle(root/'before')
        b=copy.deepcopy(a); dest=root/'after';dest.mkdir();(dest/'sources').mkdir()
        for i,p in ap.items():(dest/'sources'/i).write_bytes(p.read_bytes())
        # Remove all records for every 25th pair; change kind for every 19th remaining pair.
        pairs=sorted({(r['from_file'],r['to_file']) for r in b['relationships']}); removed=set(pairs[::25]); changed=set(pairs[::19])-removed
        rows=[]
        for r in b['relationships']:
            p=(r['from_file'],r['to_file'])
            if p in removed:continue
            if p in changed and r['kind']=='import':
                r['kind']='method';r['id']=digest({k:v for k,v in r.items() if k!='id'})
            rows.append(r)
        b['relationships']=rows;write_json(dest/'snapshot.json',b)
        times=[];loads=[];renders=[];cli=[]
        for _ in range(3):
            t=time.perf_counter();before=load_bundle(root/'before');after=load_bundle(dest);loads.append(time.perf_counter()-t)
            t=time.perf_counter();r=compare(before,after);times.append(time.perf_counter()-t)
            t=time.perf_counter();out=briefing(r,before,after,format='json');renders.append(time.perf_counter()-t)
            t=time.perf_counter();subprocess.check_output([str(Path(__file__).resolve().parents[1]/'gordian'),'compare',str(root/'before'),str(dest),'--format','json']);cli.append(time.perf_counter()-t)
        markdown=briefing(r,before,after)
        markdown_summary=json.loads(markdown.decode().rsplit('Summary: ',1)[1])
        complete=json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()+b'\n'
        print(json.dumps(dict(files=len(ap),contexts=len(a['contexts']),before_records=len(a['relationships']),after_records=len(rows),before_pairs=len(pairs),removed_pairs=len(removed),composition_changed_pairs=len(changed),comparison_changed_pairs=sum(p['status']!='retained' for p in r['dependencies']),briefing_bytes=len(out),markdown_bytes=len(markdown),markdown_summary=markdown_summary,complete_bytes=len(complete),summary=json.loads(out)['summary'],median_seconds={k:round(statistics.median(v),5) for k,v in [('load_both',loads),('compare',times),('render',renders),('fresh_cli',cli)]},peak_self_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,peak_child_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss),indent=2))

if __name__=='__main__':main()
