from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from skills.story.roadside.skill import compile
from core.figure import pose_at

def test_roadside():
    scene=dict(fps=24,objects=[],roads=dict(test=dict(x=[-30,30],z=[-4,4])))
    for v in (5,10):
        obj=dict(kind='car',route=[[-10,0],[25,0]],v0=v,v_max=v)
        s=dict(end_s=3,vehicles={'van':obj},spectators={'guest':dict(mark=[0,5],watch='van',yaw=180,color='#123456',anticipate=0)})
        w,checks=compile(s,scene)
        assert not any(x=='✗' for x,_ in checks)
        f=next(e['f'] for e in w['events'] if e['id']=='guest_pass')
        assert f==240/v
        keys=w['figures']['guest']['keys']
        assert pose_at(keys,f)['shoulder_raise_R']>60 and pose_at(keys,f+24)['shoulder_raise_R']==0
        s['spectators']['guest']['mark']=[0,1]
        assert any(x=='✗' and 'guest' in msg for x,msg in compile(s,scene)[1])

if __name__=='__main__':
    test_roadside()
    print('✓ roadside: approach, retiming, recovery and unsafe mark')
