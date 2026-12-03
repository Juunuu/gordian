import copy,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'tests')]
from test_analysis import fixture,CLI
from benchmark_audit import make_bundle
from snapshot import write_json,load_bundle
from graph import project
from analysis import analyse
from audit import discover
from export import write_observatory
from vault import write_vault
import subprocess
root=Path(sys.argv[1]);root.mkdir(exist_ok=True)
s,paths,ids,cx,cy,evidence=fixture(root/'before');s['selection']={'target':'fixture','toolchain':'fixture','all_targets':True};write_json(root/'before'/'snapshot.json',s)
b=copy.deepcopy(s);after=root/'after';after.mkdir();(after/'sources').mkdir();
for i,p in paths.items():(after/'sources'/i).write_bytes(p.read_bytes())
b['relationships']=[r for r in b['relationships'] if r['id']!=evidence['reverse']];b['diagnostics']['parse_diagnostic']=1;write_json(after/'snapshot.json',b)
g=project(s,'behaviour');an=analyse(s,g,paths);au=discover(s,paths,an,g,budget=8);v=root/'current';notes=write_vault(v,s,g,paths,an,audit=au);write_observatory(v,(s,paths),g,notes,an,audit=au)
subprocess.run([sys.executable,str(CLI),'compare',str(root/'before'),str(after),'--file','a.rs','--lens','behaviour','--observatory','--vault',str(root/'history')],check=True,capture_output=True)
start=time.perf_counter();make_bundle(root/'large');bundle=load_bundle(root/'large');g=project(bundle[0]);an=analyse(bundle[0],g,bundle[1]);v=root/'large-vault';v.mkdir();write_observatory(v,bundle,g,{},an);print(json.dumps(dict(files=len(g['nodes']),pairs=len(g['edges']),records=len(bundle[0]['relationships']),seconds=round(time.perf_counter()-start,3),package_bytes=sum(p.stat().st_size for p in (v/'gordian').rglob('*') if p.is_file()))))

from test_contract import neutral_bundle
neutral_bundle(root/'neutral');bundle=load_bundle(root/'neutral');g=project(bundle[0]);an=analyse(bundle[0],g,bundle[1]);v=root/'neutral-vault';notes=write_vault(v,bundle[0],g,bundle[1],an);write_observatory(v,bundle,g,notes,an)
