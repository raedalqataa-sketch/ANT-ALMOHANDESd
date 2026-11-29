"""Concept-scale details fitted to the envelope of a selected facade."""
import json
from functools import lru_cache
from math import dist
from pathlib import Path

from shapely.geometry import box

from .styled_massing import Mesh, STYLES, base_geometry, frame_windows, mesh_fingerprint


@lru_cache
def catalog():
    path = Path(__file__).resolve().parents[2] / "frontend/facades/identities.json"
    return {row["id"]: row for row in json.loads(path.read_text())}


def apply_identity(style, proposal, key):
    profile = catalog()[key]
    floors, thickness, height = base_geometry(proposal)
    roof = floors[-1][0]
    top = height * len(floors)
    _, _, _, old_wall, old_accent = next(row for row in STYLES if row[0] == style["id"])
    wall, accent = profile["wall"], profile["accent"]
    palette = {old_wall: wall, old_accent: accent}
    mesh = Mesh()
    mesh.faces.extend([points, palette.get(color, color)] for points, color in style["faces"])
    detail = profile["detail"]
    if detail in {"bands", "parapet", "teeth", "steps"}:
        ring = roof.difference(roof.buffer(-.15, join_style=2))
        mesh.extrude(ring, top, top + .48, wall)
        mesh.extrude(ring.buffer(.035, join_style=2), top + .48, top + .56, accent)
        if detail == "bands":
            for level, (footprint, *_) in enumerate(floors, 1):
                belt = footprint.buffer(.075, join_style=2).difference(footprint)
                mesh.extrude(belt, level * height - .16, level * height - .03, accent)
        if detail in {"teeth", "steps"}:
            for polygon in getattr(roof, "geoms", [roof]):
                ring_points = list(polygon.exterior.coords)
                for a, b in zip(ring_points, ring_points[1:]):
                    length = dist(a, b)
                    for i in range(int(length / .85)):
                        t = (i + .5) * .85 / length
                        x, y = [v + (w-v)*t for v,w in zip(a,b)]
                        mesh.extrude(box(x-.12,y-.12,x+.12,y+.12), top+.56, top+.69, accent)
                        if detail == "steps":
                            mesh.extrude(box(x-.07,y-.07,x+.07,y+.07), top+.69, top+.79, accent)
    elif detail == "frame":
        frame_windows(mesh, floors, thickness + .06, height, accent)
    else:
        for level, (_, _, _, _, openings) in enumerate(floors):
            for opening in openings["windows"]:
                x,y = opening["center"]
                half = opening["width"]/2 + .08
                along_x = opening["axis"] == "x"
                band = .25 if detail == "screen" else .16
                dx,dy = (half,band) if along_x else (band,half)
                z = level*height + 2.15
                mesh.extrude(box(x-dx,y-dy,x+dx,y+dy), z, z+.10, accent)
                if detail == "screen":
                    for i in range(1, 6):
                        offset = half*(i/3-1)
                        px,py = (x+offset,y) if along_x else (x,y+offset)
                        sx,sy = (.018,band) if along_x else (band,.018)
                        mesh.extrude(box(px-sx,py-sy,px+sx,py+sy), z-1.18,z,accent)
    result = {**style, "id":key, "title":profile["name"], "caption":profile["summary"],
              "faces":mesh.faces, "facade_style":style["id"]}
    result["mesh_revision"] = mesh_fingerprint(result)
    return result
