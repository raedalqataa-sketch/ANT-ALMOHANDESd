"""Single-floor wing placement search. Input dimensions are in decimetres."""
import argparse
import json
from pathlib import Path


def relations(brief):
    host = brief["priority"]
    if host not in {"hospitality", "family"}:
        raise ValueError("Unknown priority")
    parents = {"Reception": None, "Majlis": "Reception", "Guest WC": "Reception",
               "Living": "Reception", "Private hall": "Living", "Bath": "Private hall",
               "Dining": "Living",
               "Kitchen": "Dining" if host == "hospitality" else "Living"}
    for room in brief["rooms"]:
        if room.startswith("Bedroom "):
            parents[room] = "Private hall"
    if parents.keys() != brief["rooms"].keys():
        raise ValueError("Incomplete or unsupported room program")
    return parents


def family_routes(parents):
    """Recover interior access paths after closing the men's reception suite."""
    graph = {key: [] for key in parents if key not in {"Majlis", "Reception", "Guest WC"}}
    for key, parent in parents.items():
        if key in graph and parent in graph:
            graph[key].append(parent)
            graph[parent].append(key)
    paths = {"Living": ["Living"]}
    queue = ["Living"]
    for node in queue:
        for neighbor in graph[node]:
            if neighbor not in paths:
                paths[neighbor] = paths[node] + [neighbor]
                queue.append(neighbor)
    return {target: paths.get(target) for target in ("Dining", "Kitchen")}


def seam(a,b):
    x,y,r,t=a
    u,v,s,h=b
    if r==u or s==x:
        return (1,r if r==u else x,max(y,v),min(t,h))
    if t==v or h==y:
        return (0,t if t==v else y,max(x,u),min(r,s))
    return (0,0,0,0)


def overlap(a,b):
    return min(a[2],b[2])>max(a[0],b[0]) and min(a[3],b[3])>max(a[1],b[1])


def family_entry(layout,guest):
    """Return a clear straight exterior approach, door centre and outward normal."""
    x,y,r,t=layout.get("Family foyer",layout["Living"])
    for nx,ny in ((0,-1),(1,0),(-1,0),(0,1)):
        lo,hi=(y,t) if nx else (x,r)
        offsets=sorted(range(lo+10,hi-9), key=lambda pos:abs(2*pos-lo-hi))
        for pos in offsets:
            cx=(r if nx>0 else x) if nx else pos
            cy=(t if ny>0 else y) if ny else pos
            xs=[cx+nx*h+ny*w for h in (0,10000) for w in (-10,10)]
            ys=[cy+ny*h+nx*w for h in (0,10000) for w in (-10,10)]
            strip=(min(xs),min(ys),max(xs),max(ys))
            if not any(overlap(strip,b) for b in [*layout.values(),guest]):
                return cx,cy,nx,ny
    return None


def narrow_slot(a,b):
    for i,j in ((0,1),(1,0)):
        if min(a[j+2],b[j+2])-max(a[j],b[j])>=12:
            gap=max(a[i],b[i])-min(a[i+2],b[i+2])
            if 0<gap<10: return True
    return False


def search(brief, parents, required_seams, reserve, beam):
    """Return ranked complete layouts after the bounded placement search."""

    states=[(0,{})]
    for name,parent in parents.items():
        w,h=brief["rooms"][name]
        if not all(isinstance(k,int) and k>=15 for k in (w,h)):
            raise ValueError("Dimensions must be integer decimetres >=15")
        candidates={}
        for _,layout in states:
            if not layout:
                candidates[(0,0,w,h)]=(0,{name:(0,0,w,h)})
                continue
            x,y,r,t=layout[parent]
            for width,depth in sorted({(w,h),(h,w)}):
                positions=set()
                contact=24 if name=="Majlis" else 15
                for u in (x,r-width,(x+r-width)//2,x-width+contact,r-contact):
                    positions.update([(u,y-depth),(u,t)])
                for v in (y,t-depth,(y+t-depth)//2,y-depth+contact,t-contact):
                    positions.update([(x-width,v),(r,v)])
                for u,v in sorted(positions):
                    rect=(u,v,u+width,v+depth)
                    # Reserve the southern reception threshold and its approach.
                    center=brief["rooms"]["Reception"][0]//2
                    entrance=(center-13,-25,center+13,0)
                    if any(min(rect[2],b[2])>max(u,b[0]) and min(rect[3],b[3])>max(v,b[1])
                           for b in [*layout.values(),entrance]):
                        continue
                    _,_,lo,hi=seam(rect,layout[parent])
                    if hi-lo < (24 if name=="Majlis" else 15):
                        continue
                    result={**layout,name:rect}
                    if any(seam(result[a],result[b])[3]-seam(result[a],result[b])[2]<15
                           for a,b in required_seams if a in result and b in result):
                        continue
                    if reserve:
                        if any(narrow_slot(rect,b) for b in layout.values()): continue
                        if "Living" in result and not family_entry(result,entrance): continue
                    boxes=list(result.values())
                    span=(max(b[2] for b in boxes)-min(b[0] for b in boxes),
                          max(b[3] for b in boxes)-min(b[1] for b in boxes))
                    score=span[0]*span[1]/100+abs(span[0]-span[1])*.12
                    if "Kitchen" in result and "Dining" in result:
                        _,_,l,h1=seam(result["Kitchen"],result["Dining"])
                        if h1-l<12: score+=45
                    for hub in result:
                        remaining=sum(key not in result and origin==hub for key,origin in parents.items())
                        if not remaining: continue
                        a,b,c,d=result[hub]
                        free=2*(c-a+d-b)
                        for other in boxes:
                            if other!=result[hub]:
                                _,_,low,high=seam(result[hub],other)
                                free-=max(0,high-low)
                        score+=max(0,remaining*27-free)*4
                    candidates[tuple(boxes)]=(score,result)
        states=sorted(candidates.values(),key=lambda a:(a[0],tuple(a[1].values())))[:beam]
        if not states: raise ValueError("Bounded search exhausted at "+name)
    return [layout for _,layout in states]


def place(brief, beam=180):
    parents=relations(brief)
    if not all(family_routes(parents).values()):
        raise ValueError("Missing family-side food access")
    shared=brief.get("shared_table",False)
    if shared:
        order=["Reception","Majlis","Living","Dining","Kitchen","Guest WC"]
        parents={k:parents[k] for k in dict.fromkeys(order+list(parents))}
        parents["Kitchen"]="Dining"
    seams=[("Reception","Dining")] if shared else []
    return parents,search(brief,parents,seams,shared,beam)[0]


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("program",type=Path)
    args=parser.parse_args()
    brief=json.loads(args.program.read_text())
    parents,geometry=place(brief)
    plan=dict(parents=parents,geometry_dm=geometry)
    if brief.get("shared_table"):
        center=brief["rooms"]["Reception"][0]//2
        plan["entries_dm"]={"Reception":[center,0,0,-1],
                            "Living":family_entry(geometry,(center-13,-25,center+13,0))}
        plan["door_pairs"]=[[parent,room] for room,parent in parents.items() if parent]
        plan["door_pairs"].append(["Reception","Dining"])
    print(json.dumps(plan))
