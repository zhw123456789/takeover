"""Vehicle traffic with stationary spectators reacting to a passing vehicle."""
import math
from skills.story.vehicles import skill as traffic
from core.vehicle import KINDS

VERSION = '1.0'


def clearance(x, z, row, kind):
    """XZ distance from a mark to the oriented vehicle footprint."""
    a, b, yaw = row[:3]
    r = math.radians(yaw)
    dx, dz = x-a, z-b
    w = abs(dx*math.cos(r)-dz*math.sin(r))
    l = abs(dx*math.sin(r)+dz*math.cos(r))
    return math.hypot(max(0, w-kind['w']/2), max(0, l-kind['l']/2))


def compile(spec, scene):
    world, rows = traffic.compile(spec, scene)
    fps = scene['fps']
    for name, person in spec.get('spectators', {}).items():
        if name in world['vehicles']:
            raise ValueError('Spectators need unique names')
        x, z = person['mark']
        target = person['watch']
        track = world['vehicles'][target]['track']
        def distance(p):
            return math.hypot(x-p[0], z-p[1])
        hit = min((i for i,p in enumerate(track) if p[5]), key=lambda i: distance(track[i]))
        t = hit - round(person.get('anticipate', .2)*fps)
        base = dict(x=x, z=z, lift=person.get('lift', 0), yaw=person['yaw'],
                    hip_out_L=7, hip_out_R=7, shoulder_out_R=9, shoulder_out_L=9, elbow_L=12)
        side = person.get('side','R')
        if side not in ('L','R'):
            raise ValueError('Shielding arm must be L or R')
        turn = person.get('turn', 45)
        strength = person.get('flinch', 1)
        keys = []
        for dt, angle, k in [(-.65,0,0),(-.24,.15,.08),(0,.35,1),(.27,.85,.86),(.85,1,0)]:
            pose = dict(base, neck_twist=angle*turn*.6, spine_twist=angle*turn*.4,
                        spine_bend=18*k*strength, neck_bend=-9*k*strength,
                        knee_L=32*k*strength, knee_R=32*k*strength,
                        hip_raise_L=16*k*strength, hip_raise_R=16*k*strength)
            pose['shoulder_raise_'+side] = 79*k*strength
            pose['elbow_'+side] = 12 + 94*k*strength
            keys.append(dict(f=t+round(dt*fps),pose=pose))
        world['figures'][name] = dict(height=person.get('height',1.75), color=person['color'],
            head_color=person.get('head_color','#ebc49e'),weapon=False,keys=keys)
        world['events'].append(dict(id=name+'_pass',f=hit,kind='pass',actor=target,subject=name))
        margin, vehicle = min((clearance(x,z,p,KINDS[v['kind']]),vid)
                              for vid,v in world['vehicles'].items() if not KINDS[v['kind']].get('air')
                              for p in v['track'] if p[5])
        rows.append(('✓' if margin>1 else '✗',f'{name} watches {target} pass at f{hit}, closest traffic to mark {vehicle} {margin:.2f} m (need >1 m)'))
    return world, rows
