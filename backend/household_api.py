import json
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Literal
from xml.etree.ElementTree import Element, SubElement, tostring

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from assl.strategies.household import generate

router=APIRouter()
worker=Lock()
names={"Reception":"بهو الضيافة","Majlis":"مجلس الرجال","Guest WC":"حمام الضيوف","Living":"صالة الأسرة","Private hall":"موزع النوم","Bath":"حمام الأسرة","Dining":"طعام","Kitchen":"مطبخ","Family foyer":"بهو الأسرة","Night lobby":"موزع خاص","Women":"مجلس النساء","Elder lobby":"موزع الجناح","Elder bedroom":"غرفة كبار السن","Elder bath":"حمام الجناح"}


class Request(BaseModel):
    program: Literal["weekly","economic","extended"]
    bedrooms: int=Field(ge=2,le=4)
    cap: int=Field(ge=60,le=450)


def diagram(g):
    bounds=g["env"].bounds
    x,y,r,t=bounds
    svg=Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox=f"{x-3} {-t-3} {r-x+6} {t-y+6}")
    def path(coords,color,width,fill="none"):
        points=" ".join(f"{px:.3f},{-py:.3f}" for px,py in coords)
        SubElement(svg,"polyline",points=points,stroke=color,fill=fill,attrib={"stroke-width":str(width)})
    for k,p in g["rooms"].items():
        path(p.exterior.coords,"none",0,"#e6ddcb" if k in ("Majlis","Reception","Guest WC") else "#deebe3")
    for p in getattr(g["walls"],"geoms",[g["walls"]]):
        for ring in [p.exterior,*p.interiors]:path(ring.coords,"#243c35",.05)
    for p in g["windows"].values():path(p.coords,"#39849a",.09)
    for p in g["steps"]:path(p.coords,"#90734c",.05)
    for *_,arc in g["swings"]:path(arc,"#956f4f",.035)
    for k,p in g["rooms"].items():
        SubElement(svg,"text",x=str(p.centroid.x),y=str(-p.centroid.y),attrib={"text-anchor":"middle","font-size":".43"}).text=names.get(k,"نوم "+k.split()[-1])
    return tostring(svg,encoding="unicode")


@lru_cache(maxsize=24)
def solve(program,bedrooms,cap):
    b=json.loads((Path(__file__).parent/"household_programs"/(program+".json")).read_text())
    rooms=b["rooms"]
    for i in range(1,5):
        key=f"Bedroom {i}"
        if i<=bedrooms:rooms.setdefault(key,[38,38])
        else:rooms.pop(key,None)
    b["access_from"]={k:v for k,v in b.get("access_from",{}).items() if k in rooms}
    b["cap_m2"]=cap
    minimum=sum(w*h/100 for w,h in rooms.values())
    if minimum>cap:raise HTTPException(422,f"مساحات الفراغات المطلوبة {minimum:.2f} م² وتتجاوز سقف {cap} م².")
    variants,_=generate(b)
    return {"engine":"household-4bf3a22","plans":[{"area":round(g["gross"],2),"svg":diagram(g)} for g in variants]}


@router.post("/api/household/plans")
def plans(req:Request):
    if not worker.acquire(blocking=False):raise HTTPException(429,"المولد مشغول، أعد المحاولة بعد قليل.")
    try:return solve(req.program,req.bedrooms,req.cap)
    finally:worker.release()
