"""Topology-preserving local-metre circuit geometry.

Source vertex order is retained: no nearest-neighbour reordering or polygon repair.
The flat equirectangular projection is adequate for a few-km map, not surveying.
"""
from __future__ import annotations

from bisect import bisect_right
from copy import deepcopy
from dataclasses import dataclass, field
import math

from ..schemas import finite_number

EARTH_RADIUS_M = 6_371_008.8


def angle_difference(a: float, b: float) -> float:
    return (a - b + math.pi) % (2 * math.pi) - math.pi


@dataclass(frozen=True)
class TrackGeometry:
    id: str
    name: str
    points: tuple[tuple[float, float], ...]
    width_m: float = 12.0
    provenance: dict = field(default_factory=dict)
    pit_path: dict = field(default_factory=dict)
    metadata: dict = field(default_factory=dict)
    s_m: tuple[float, ...] = field(init=False, repr=False)
    heading_rad: tuple[float, ...] = field(init=False, repr=False)
    curvature: tuple[float, ...] = field(init=False, repr=False)
    length_m: float = field(init=False)

    def __post_init__(self):
        if not isinstance(self.id, str) or not self.id or not isinstance(self.name, str):
            raise ValueError("track id/name required")
        if not 2 <= finite_number("width_m", self.width_m) <= 50:
            raise ValueError("width_m must be in [2,50]")
        points = tuple(tuple(finite_number("point", v) for v in p) for p in self.points)
        if not 5 <= len(points) <= 20000 or any(len(p) != 2 for p in points):
            raise ValueError("track needs 4-19999 two-dimensional vertices and closure")
        if math.dist(points[0], points[-1]) > 1e-5:
            raise ValueError("track must be closed")
        distances = tuple(math.dist(a, b) for a, b in zip(points, points[1:]))
        if any(d < 1e-5 or d > 2000 for d in distances):
            raise ValueError("degenerate or implausibly long track segment")
        cumulative = [0.0]
        for d in distances:
            cumulative.append(cumulative[-1] + d)
        if not 100 <= cumulative[-1] <= 40000:
            raise ValueError("implausible circuit length")
        n = len(points) - 1
        # A distance-based tangent window regularizes digitization noise, not topology.
        def point_at(s):
            s %= cumulative[-1]
            i = min(n - 1, bisect_right(cumulative, s) - 1)
            u = (s - cumulative[i]) / distances[i]
            return (points[i][0] + u * (points[i+1][0] - points[i][0]),
                    points[i][1] + u * (points[i+1][1] - points[i][1]))
        window = min(12.0, cumulative[-1] / 100)
        headings = []
        for s in cumulative[:-1]:
            a, b = point_at(s-window), point_at(s+window)
            headings.append(math.atan2(b[1]-a[1], b[0]-a[0]))
        curvature = []
        for i in range(n):
            span = (cumulative[(i+1) % n] - cumulative[(i-1) % n]) % cumulative[-1]
            curvature.append(angle_difference(headings[(i+1) % n], headings[(i-1) % n]) / span)
        object.__setattr__(self, "points", points)
        object.__setattr__(self, "s_m", tuple(cumulative))
        object.__setattr__(self, "length_m", cumulative[-1])
        object.__setattr__(self, "heading_rad", tuple(headings + headings[:1]))
        object.__setattr__(self, "curvature", tuple(curvature + curvature[:1]))
        if not self.pit_path:
            # A synthetic branch on the first 350 m, never presented as real pit geometry.
            span = min(350.0, self.length_m * .12)
            path = []
            for j in range(41):
                s = span * j / 40
                x, y, h, _ = self.sample(s)
                offset = -(self.width_m * .75) * math.sin(math.pi * j / 40) ** 2
                path.append([x - math.sin(h)*offset, y + math.cos(h)*offset])
            path_length = sum(math.dist(a,b) for a,b in zip(path,path[1:]))
            object.__setattr__(self, "pit_path", {"points": path, "entry_s_m": 0.0,
                "exit_s_m": span, "length_m": path_length, "service_fraction": .45,
                "quality": "estimated", "assumptions": "Synthetic offset branch after source start; not a surveyed pit lane."})

    def sample(self, progress_m: float) -> tuple[float, float, float, float]:
        s = progress_m % self.length_m
        i = min(len(self.points)-2, bisect_right(self.s_m, s)-1)
        u = (s-self.s_m[i])/(self.s_m[i+1]-self.s_m[i])
        a,b = self.points[i], self.points[i+1]
        h = self.heading_rad[i] + u * angle_difference(self.heading_rad[i+1], self.heading_rad[i])
        k = self.curvature[i] + u*(self.curvature[i+1]-self.curvature[i])
        return a[0]+u*(b[0]-a[0]), a[1]+u*(b[1]-a[1]), h, k

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "length_m": self.length_m,
                "points": [list(p) for p in self.points], "width_m": self.width_m,
                "pit_path": deepcopy(self.pit_path), "provenance": deepcopy(self.provenance),
                "direction": "source_vertex_order", "checkpoints_m": [self.length_m*i/4 for i in range(4)],
                "metadata": deepcopy(self.metadata)}


def normalize_geojson(payload: dict, overrides: dict | None = None) -> TrackGeometry:
    """Validate one untrusted LineString feature and project/resample it in order."""
    overrides = {} if overrides is None else dict(overrides)
    if not isinstance(payload, dict) or payload.get("type") != "Feature":
        raise ValueError("expected a GeoJSON Feature")
    properties, geometry = payload.get("properties"), payload.get("geometry")
    if not isinstance(properties, dict) or not isinstance(geometry, dict) or geometry.get("type") != "LineString":
        raise ValueError("only closed LineString circuit features are supported")
    coordinates = geometry.get("coordinates")
    if not isinstance(coordinates, list) or not 4 <= len(coordinates) <= 20000:
        raise ValueError("invalid coordinate count")
    parsed = []
    for p in coordinates:
        if not isinstance(p, (list,tuple)) or len(p) < 2:
            raise ValueError("coordinate must have longitude/latitude")
        lon, lat = finite_number("longitude", p[0]), finite_number("latitude", p[1])
        if not -180 <= lon <= 180 or not -85 <= lat <= 85:
            raise ValueError("longitude/latitude out of range")
        if not parsed or (lon,lat) != parsed[-1]:
            parsed.append((lon,lat))
    lon0,lat0 = parsed[0]
    xy = [(EARTH_RADIUS_M*math.radians(lon-lon0)*math.cos(math.radians(lat0)),
           EARTH_RADIUS_M*math.radians(lat-lat0)) for lon,lat in parsed]
    if math.dist(xy[0],xy[-1]) > 100:
        raise ValueError("open circuit: closing gap exceeds 100 m")
    if math.dist(xy[0],xy[-1]) > .001:
        xy.append(xy[0])
    else:
        xy[-1] = xy[0]
    if overrides.get("reverse", False):
        xy = list(reversed(xy))
    # Resampling retains source arc order even at figure-eight crossings.
    cumulative = [0.0]
    for a,b in zip(xy,xy[1:]):
        cumulative.append(cumulative[-1]+math.dist(a,b))
    length = cumulative[-1]
    if not 100 <= length <= 40000:
        raise ValueError("implausible projected length")
    spacing = finite_number("spacing_m", overrides.get("spacing_m", 8.0), 2)
    count = min(10000,max(20,math.ceil(length/spacing)))
    points=[]
    for j in range(count):
        s=j*length/count
        i=min(len(xy)-2,bisect_right(cumulative,s)-1)
        u=(s-cumulative[i])/(cumulative[i+1]-cumulative[i])
        points.append(tuple(xy[i][axis]+u*(xy[i+1][axis]-xy[i][axis]) for axis in (0,1)))
    points.append(points[0])
    return TrackGeometry(id=str(overrides.get("id", properties.get("id", ""))),
        name=str(properties.get("Name", properties.get("name", "Unnamed circuit"))),
        points=tuple(points), width_m=overrides.get("width_m",12.0),
        provenance=deepcopy(overrides.get("provenance", {"quality":"estimated"})),
        metadata={"source_id": properties.get("id"), "location": properties.get("Location"),
                  "published_length_m": properties.get("length"), "projection": "local_equirectangular",
                  "origin_lon_lat": [lon0,lat0], "start_quality":"source_first_vertex_unverified",
                  "direction_quality":"source_order_unverified", "width_quality":"estimated",
                  "overpass_handling":"ordered arc length; elevation not simulated"})


def project_to_track(position, previous_s: float | None, geometry: TrackGeometry,
                     window_m: float = 120.0) -> dict:
    """Closest segment projection, locally constrained when a previous arc exists.

    A mandatory local window with previous_s prevents branch jumps at Suzuka's
    crossing. Returned progress is unwrapped near previous_s, never a lap counter.
    """
    if not isinstance(position,(list,tuple)) or len(position)!=2:
        raise ValueError("position must be (x_m,y_m)")
    x,y = (finite_number("position",p) for p in position)
    finite_number("window_m",window_m,1)
    if previous_s is not None:
        previous_s=finite_number("previous_s",previous_s)
    best=None
    for i,(a,b) in enumerate(zip(geometry.points,geometry.points[1:])):
        midpoint=(geometry.s_m[i]+geometry.s_m[i+1])/2
        if previous_s is not None:
            midpoint=previous_s+((midpoint-previous_s+geometry.length_m/2)%geometry.length_m-geometry.length_m/2)
            if abs(midpoint-previous_s)>window_m+(geometry.s_m[i+1]-geometry.s_m[i])/2:
                continue
        dx,dy=b[0]-a[0],b[1]-a[1]
        u=max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/(dx*dx+dy*dy)))
        px,py=a[0]+u*dx,a[1]+u*dy
        distance=math.hypot(x-px,y-py)
        s=geometry.s_m[i]+u*(geometry.s_m[i+1]-geometry.s_m[i])
        if previous_s is not None:
            s=previous_s+((s-previous_s+geometry.length_m/2)%geometry.length_m-geometry.length_m/2)
        candidate=(distance,abs(s-(previous_s or 0)),s,px,py,dx,dy,i)
        if best is None or candidate[:2]<best[:2]:
            best=candidate
    if best is None:
        raise ValueError("no segment in projection window")
    distance,_,s,px,py,dx,dy,i=best
    lateral=((x-px)*(-dy)+(y-py)*dx)/math.hypot(dx,dy)
    return {"progress_m":s,"distance_m":distance,"lateral_m":lateral,"segment":i,
            "x_m":px,"y_m":py}
