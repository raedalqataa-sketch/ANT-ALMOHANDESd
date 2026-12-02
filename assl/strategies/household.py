"""Ground-floor household composition benchmark; all exported lengths in metres."""
import argparse
import json
import math
from collections import Counter, defaultdict, deque
from itertools import combinations
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box, mapping
from shapely.ops import unary_union
from .program_wings import family_entry, search

BASE = ["Reception","Majlis","Living","Dining","Kitchen","Guest WC","Private hall","Bath"]
EXTRAS = ["Women","Elder lobby","Elder bedroom","Elder bath","Guest bedroom","Family foyer","Night lobby"]
FORMS = ["straight","chamfer","polygon","arc"]


def contract(b):
    unknown=set(b)-{"rooms","priority","shared_table","cap_m2","optional","forms","adjacent","floors","entry_policy","access_from","users","private"}
    if unknown: raise ValueError(f"Unsupported fields: {sorted(unknown)}")
    if b.get("floors",1)!=1 or b.get("entry_policy","men+family/women")!="men+family/women":
        raise ValueError("Unsupported floor or entry program")
    if b["priority"] not in ("hospitality","family"): raise ValueError("Unknown priority")
    rooms=b["rooms"]
    unsupported=[k for k in rooms if k not in BASE+EXTRAS and not k.startswith("Bedroom ")]
    if unsupported or set(BASE)-rooms.keys(): raise ValueError(f"Unsupported or missing rooms: {unsupported}, {set(BASE)-rooms.keys()}")
    elder={k for k in rooms if k.startswith("Elder")}
    if elder and elder!=set(EXTRAS[1:4]): raise ValueError("Elder suite requires lobby, bedroom and bath")
    if any(len(v)!=2 or any(type(x)!=int or x<15 for x in v) for v in rooms.values()): raise ValueError("Invalid room dimensions in dm")
    if not b.get("forms",FORMS):raise ValueError("Empty form preference")
    if set(b.get("optional",[]))-rooms.keys() or set(b.get("forms",FORMS))-set(FORMS):raise ValueError("Unknown optional room or form")
    for target,parent in b.get("access_from",{}).items():
        if target not in rooms or parent not in rooms or target=="Reception":raise ValueError("Unsupported requested access")
    if set(b.get("private",[]))-rooms.keys():raise ValueError("Unknown private room")
    for key,user in b.get("users",{}).items():
        if key not in rooms or user not in ("family","guest","both"):raise ValueError("Unknown room user")
    for pair in b.get("adjacent",[]):
        if len(pair)!=2 or set(pair)-rooms.keys():raise ValueError("Invalid requested adjacency")
    minimum=sum(w*h/100 for k,(w,h) in rooms.items() if k not in b.get("optional",[]))
    if minimum>b["cap_m2"]:raise ValueError(f"Required room modules {minimum:.2f} m2 exceed cap {b['cap_m2']:.2f} m2")


def topology(b, mode):
    # Vary both the service-side and the guest-side connection of the table.
    food=[("Living","Dining"),("Dining","Kitchen")]
    if mode==1:food=[("Living","Kitchen"),("Kitchen","Dining")]
    if mode==2:food=[("Living","Dining"),("Living","Kitchen")]
    links=[("Reception","Majlis"),("Reception","Living"),*food,("Reception","Guest WC"),("Living","Private hall"),("Private hall","Bath")]
    hosts={"Women":"Living","Elder lobby":"Private hall","Elder bedroom":"Elder lobby","Elder bath":"Elder lobby","Guest bedroom":"Reception"}
    links.extend((parent,k) for k,parent in hosts.items() if k in b["rooms"])
    for room in b["rooms"]:
        if room.startswith("Bedroom "):links.append(("Private hall",room))
    if "Family foyer" in b["rooms"]:links.append(("Living","Family foyer"))
    if "Night lobby" in b["rooms"]:links.append(("Private hall","Night lobby"))
    links=[(b.get("access_from",{}).get(k,p),k) for p,k in links]
    pending=list(links);links=[];placed={"Reception"}
    while pending:
        edge=next((e for e in pending if e[0] in placed),None)
        if not edge:raise ValueError("Cyclic access requirements")
        links.append(edge);placed.add(edge[1]);pending.remove(edge)
    cross=[(("Reception" if mode==0 else "Majlis"),"Dining")] if b.get("shared_table") else []
    return {"Reception":None,**{k:p for p,k in links}},links+cross,cross


def lines(g):
    if g.geom_type=="LineString" and g.length:return [g]
    return [l for child in getattr(g,"geoms",[]) for l in lines(child)]


def segment(edge,width,f=.5):
    return LineString([edge.interpolate(edge.length*f+s*width/2) for s in (-1,1)])


def outline(rooms,form,entries,host):
    if form=="straight":return
    room=rooms[host]; env=unary_union(list(rooms.values()))
    for p,q in zip(room.exterior.coords,list(room.exterior.coords)[1:]):
        edge=LineString([p,q])
        for span in sorted(lines(edge.intersection(env.boundary)),key=lambda v:-v.length):
            if span.length<2.4:continue
            a,b=segment(span,2.2).coords
            c=Point((a[0]+b[0])/2,(a[1]+b[1])/2)
            dx,dy=(b[0]-a[0])/2.2,(b[1]-a[1])/2.2
            nx,ny=dy,-dx
            if room.contains(Point(c.x+.05*nx,c.y+.05*ny)):nx,ny=-nx,-ny
            profile={"chamfer":[(-1.1,0),(-.7,.45),(.7,.45),(1.1,0)],
                     "polygon":[(-1.1,0),(-.8,.42),(0,.65),(.8,.42),(1.1,0)],
                     "arc":[(1.1*math.cos(i*math.pi/32),1.1*math.sin(i*math.pi/32)) for i in range(33)]}[form]
            points=[(c.x+t*dx+h*nx,c.y+t*dy+h*ny) for t,h in profile]
            points[0],points[-1]=(b,a) if form=="arc" else (a,b)
            bay=Polygon(points)
            if bay.intersection(env).area>1e-7 or any(bay.distance(e)<.15 for e in entries):continue
            merged=room.union(bay)
            if merged.geom_type=="Polygon":rooms[host]=merged;return
    raise ValueError("Living: no free 2.20 m frontage for seating bay")


def geometry(b,layout,links,form):
    rooms={k:box(*(x/10 for x in v)) for k,v in layout.items()}
    center=b["rooms"]["Reception"][0]//2
    family_host="Family foyer" if "Family foyer" in rooms else "Living"
    entry={"Reception":(center,0,0,-1),family_host:family_entry(layout,(center-13,-25,center+13,0))}
    steps=[]; porches=[];doors=[]; graph=defaultdict(dict)
    def opening(a,k,edge):
        doors.append((a,k,edge));graph[a][k]=graph[k][a]=edge.centroid.coords[0]
    for room,(x,y,nx,ny) in entry.items():
        def pt(h,w):return x/10+h*nx+w*ny,y/10+h*ny-w*nx
        width=2 if room=="Reception" else 1.4
        opening("Outside "+room,room,LineString([pt(0,-width/2),pt(0,width/2)]))
        half=width/2+.15
        porches.append(Polygon([pt(h,w) for h,w in [(0,-half),(2.4,-half),(2.4,half),(0,half)]]))
        steps.extend(LineString([pt(h,-half),pt(h,half)]) for h in (1.5,1.8,2.1,2.4))
    for host in ("Living","Majlis","Dining"):
        try:outline(rooms,form,porches,host);break
        except ValueError:
            if host=="Dining":raise
    env=unary_union(list(rooms.values()))
    if any(p.intersection(env).area>1e-7 for p in porches) or porches[0].intersects(porches[1]):raise ValueError("Entry approach obstructed")
    for a,k in links:
        spans=lines(rooms[a].boundary.intersection(rooms[k].boundary))
        width=2 if k=="Majlis" else .95
        if not spans or max(s.length for s in spans)<width+.19:raise ValueError(f"Door {a}/{k}: insufficient host")
        from ..openings_009 import shared_edge,opening_fits
        seg=segment(max(spans,key=lambda s:s.length),width)
        host_edge=shared_edge({"polygon":rooms[a].exterior.coords},{"polygon":rooms[k].exterior.coords})
        opening_data=dict(center=list(seg.centroid.coords[0]),width=width,axis="x" if seg.bounds[1]==seg.bounds[3] else "y")
        if not host_edge or not opening_fits(opening_data,host_edge):raise ValueError(f"009 opening host: {a}/{k}")
        opening(a,k,seg)
    walls=unary_union([r.boundary for r in rooms.values()]).buffer(.1,join_style=2)
    gross=env.buffer(.1,join_style=2).area
    if gross>b["cap_m2"]:raise ValueError(f"Gross {gross:.2f} > cap {b['cap_m2']}")
    if abs(env.area-sum(r.area for r in rooms.values()))>1e-6:raise ValueError("Room overlap")
    for _,_,e in doors:walls=walls.difference(e.buffer(.12,cap_style=2))
    opaque=walls
    windows={}
    for k,r in rooms.items():
        if k in ("Reception","Private hall","Elder lobby"):continue
        spans=[]
        for p,q in zip(r.exterior.coords,list(r.exterior.coords)[1:]):
            g=LineString([p,q]).intersection(env.boundary)
            for _,_,e in doors:g=g.difference(e.buffer(.25))
            spans.extend(lines(g))
        width=.55 if k in ("Guest WC","Bath","Elder bath") else 1
        if not spans or max(s.length for s in spans)<width+.18:raise ValueError(f"{k}: exterior window needs {width+.18:.2f} m")
        windows[k]=segment(max(spans,key=lambda s:s.length),width)
        walls=walls.difference(windows[k].buffer(.12,cap_style=2))
    def route(start,end,blocked):
        queue=deque([[start]]);seen={start}
        while queue:
            seq=queue.popleft()
            if seq[-1]==end:
                pts=[]
                for a,k in zip(seq,seq[1:]):
                    if a in rooms:pts.append(rooms[a].representative_point().coords[0])
                    pts.append(graph[a][k])
                pts.append(rooms[end].representative_point().coords[0])
                line=LineString(pts)
                if opaque.intersects(line):raise ValueError(f"Path {start}/{end} crosses wall")
                return seq,line
            for k in graph[seq[-1]]:
                if k not in seen|blocked:seen.add(k);queue.append(seq+[k])
        raise ValueError(f"No permitted path {start}/{end}")
    public={"Reception","Majlis","Guest WC"}
    family={k:route("Outside "+family_host,k,public|{"Guest bedroom"}) for k in rooms.keys()-public-{"Guest bedroom"}}
    guest=route("Outside Reception","Majlis",set(rooms)-public)
    if b.get("shared_table"):
        _,tail=route("Majlis","Dining",set(rooms)-public-{"Dining"})
        guest=(guest[0]+route("Majlis","Dining",set(rooms)-public-{"Dining"})[0][1:],LineString(list(guest[1].coords)+list(tail.coords)[1:]))
    if "Guest bedroom" in rooms:route("Guest bedroom","Guest WC",set(rooms)-public-{"Guest bedroom"})
    for k,user in b.get("users",{}).items():
        if user in ("guest","both"):route("Outside Reception",k,set(rooms)-public-{k,"Dining"})
        if user in ("family","both"):route("Outside "+family_host,k,public-{k})
    for i in range(21):
        eye=guest[1].interpolate(i/20,normalized=True)
        for k,r in rooms.items():
            if k.startswith("Bedroom") or k=="Elder bedroom" or k in b.get("private",[]):
                if not LineString([eye,r.centroid]).intersects(opaque):raise ValueError(f"Guest sightline to {k} centre at sample {i}")
    swings=[];sectors=[]
    for a,k,e in doors:
        width=e.length; sides=2 if width>1.3 else 1
        best=None
        for target in [k,a]:
            if target not in rooms:continue
            for flip in (False,True):
                trial=[];swept=[]
                for j in range(sides):
                    coords=list(e.coords)[::(-1 if bool(j)^flip else 1)]
                    (x,y),(u,v)=coords
                    angle=math.atan2(v-y,u-x)
                    sign=1 if rooms[target].contains(Point(e.centroid.x-.05*math.sin(angle),e.centroid.y+.05*math.cos(angle))) else -1
                    rad=width/sides
                    arc=[(x+rad*math.cos(angle+sign*t*math.pi/48),y+rad*math.sin(angle+sign*t*math.pi/48)) for t in range(25)]
                    sector=Polygon([(x,y),*arc])
                    trial.append((x,y,rad,angle,sign,arc));swept.append(sector)
                if all(rooms[target].buffer(.001).covers(s) and s.intersection(opaque).area<.016 and all(s.intersection(o).area<.001 for o in sectors) for s in swept):
                    best=trial,swept;break
            if best:break
        if not best:raise ValueError(f"Door swing obstructed: {a}/{k}")
        swings+=best[0];sectors+=best[1]
    furniture={}
    for k in ["Majlis","Living"]+[s for s in rooms if s.startswith("Bedroom") or s=="Elder bedroom"]:
        w,h=(1.5,2) if "edroom" in k else (2,.85)
        r=rooms[k];x,y,u,v=r.bounds
        for fw,fh in ((w,h),(h,w)):
            for ix in range(9):
                for iy in range(9):
                    ax=x+.14+(u-x-fw-.28)*ix/8
                    ay=y+.14+(v-y-fh-.28)*iy/8
                    item=box(ax,ay,ax+fw,ay+fh)
                    if r.buffer(-.10).covers(item) and all(not item.intersects(s) for s in sectors) and all(item.distance(path)>.3 for _,path in [guest,*family.values()]):
                        furniture[k]=item;break
                if k in furniture:break
            if k in furniture:break
        if k not in furniture:raise ValueError(f"{k}: furniture or circulation clash")
    from ..layout_critic_010 import corridor_metrics
    halls=unary_union([p for k,p in rooms.items() if k in {"Private hall","Elder lobby","Night lobby","Family foyer","Reception"}])
    circulation=corridor_metrics([],region=halls)
    return locals()


def generate(b):
    contract(b)
    variants=[];reasons=Counter()
    for mode in range(3):
        parents,links,cross=topology(b,mode)
        seams=cross+b.get("adjacent",[])
        try:layouts=search(b,parents,seams,True,180 if mode==1 else 90)
        except ValueError as exc:reasons[str(exc)]+=1;continue
        for layout in layouts:
            forms=b.get("forms",FORMS)
            try:g=geometry(b,layout,links,forms[mode%len(forms)])
            except ValueError as exc:reasons[str(exc)]+=1;continue
            edges={frozenset(pair) for pair in links}
            wing_metrics=tuple(round(g["rooms"][k].centroid.distance(g["doors"][i][2].centroid),1)
                               for k in ("Kitchen","Dining","Private hall") for i in (0,1))
            if any(wing_metrics==v["wing_metrics"] or edges==v["edges"] or abs(g["env"].length-v["env"].length)<.02 for v in variants):
                reasons["duplicate network or perimeter"]+=1;continue
            g["wing_metrics"]=wing_metrics;g["edges"]=edges;g["mode"]=mode;variants.append(g);break
    if not variants and b.get("optional"):
        key=b["optional"][-1]
        reduced={**b,"rooms":{k:v for k,v in b["rooms"].items() if k!=key},"optional":b["optional"][:-1]}
        try:variants,other=generate(reduced);reasons.update(other)
        except ValueError as exc:reasons[str(exc)]+=1
        reasons["optional omission attempted: "+key]+=1
    return variants,dict(reasons)
