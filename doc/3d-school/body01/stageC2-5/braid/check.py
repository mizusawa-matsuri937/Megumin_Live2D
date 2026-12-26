"""Read-only reuse of the stage SAT tests. All transient files are confined here."""
from pathlib import Path
import argparse,sys,json
sys.dont_write_bytecode=True
D=Path(__file__).resolve().parent
sys.path.insert(0,str(D.parent/'qa'/'mesh'))
import geometry_check as qa
qa.D=D
qa.exact.D=D
def audit(stem,eng):
 p=D/(stem+'.npz')
 x=qa.load_npz(p,stem,'part')
 z=qa.run(x,eng)
 z['sha256']=qa.sha(p)
 assert all(entry['self']['abnormal_pairs']==0 and entry['topology']['same_direction_pairs']==0 and entry['topology']['with_open_boundary']==0 and entry['topology']['components']==1 and entry['topology']['edge_incidence'].keys()=={2} and entry['duplicate_faces']==0 and entry['zero_area']==0 for entry in z['self_checks'].values())
 assert all(entry['contact_pairs']==0 and entry['min_gap_BU']>0 for entry in z['pair_checks'])
 (D/(stem+'_check.json')).write_text(json.dumps(z,indent=2)+'\n')
if __name__=='__main__':
 a=argparse.ArgumentParser()
 a.add_argument('names',nargs='*',default=['cord'])
 args=a.parse_args()
 assert set(args.names)<={'trial','front','cord'}
 with qa.Engine() as engine:
  for name in args.names:audit(name,engine)
