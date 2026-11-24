"""Pinned, bounded data-only GeoJSON importer; network is opt-in."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from urllib.request import urlopen, Request

from .geometry import normalize_geojson

SOURCE_REVISION = "8094e957b8d6aa8b9f4510c93968556cccd30e02"
SOURCE_SHA256 = "7dcd3b9a5fe25b46c7ea276ea513475854a4187cebcf4384f9cd9a3465deee55"
LICENSE_SHA256 = "f093960027c8ebcc3220000b8316ec29cc6f9149b7625ebad02524bf44ebf2f3"
SOURCE_URI = "https://github.com/bacinger/f1-circuits"
_SOURCE_ROOT = Path(__file__).resolve().parents[2] / "data" / "tracks"
DEFAULT_ROOT = _SOURCE_ROOT if (_SOURCE_ROOT/"catalog.json").is_file() else Path(sys.prefix)/"share"/"f1lab"/"tracks"
ALIASES = {
    "it-1922":"monza", "gb-1948":"silverstone", "mc-1929":"monaco", "be-1925":"spa",
    "jp-1962":"suzuka", "au-1953":"melbourne", "bh-2002":"bahrain", "cn-2004":"shanghai",
    "es-1991":"barcelona", "ca-1978":"montreal", "fr-1969":"paul_ricard", "at-1969":"red_bull_ring",
    "de-1932":"hockenheim", "hu-1986":"hungaroring", "sg-2008":"singapore", "ru-2014":"sochi",
    "us-2012":"austin", "mx-1962":"mexico", "br-1940":"interlagos", "ae-2009":"yas_marina",
    "it-1953":"imola", "de-1927":"nurburgring", "pt-2008":"portimao", "it-1914":"mugello",
    "my-1999":"sepang", "nl-1948":"zandvoort", "az-2016":"baku", "sa-2021":"jeddah",
    "us-2022":"miami", "us-2023":"las_vegas", "qa-2004":"lusail", "tr-2005":"istanbul",
    "ar-1952":"buenos_aires", "us-1956":"watkins_glen", "pt-1972":"estoril",
    "us-1909":"indianapolis", "br-1977":"jacarepagua", "za-1961":"kyalami",
    "fr-1960":"magny_cours", "es-2026":"madrid",
}


def import_catalog(source_revision: str = SOURCE_REVISION, refresh: bool = False,
                   root: str | Path | None = None) -> dict:
    """Validate every map; persist successes plus explicit failures/checksums.

    Only the audited revision/checksum is accepted; updating the pin is a source
    change, never an implicit fetch of a moving branch. Cached raw data is checked
    on every import. JSON/geometry is data, and no upstream code is executed.
    """
    if source_revision != SOURCE_REVISION or not re.fullmatch(r"[0-9a-f]{40}", source_revision):
        raise ValueError("unsupported source revision; update the audited pin explicitly")
    root = DEFAULT_ROOT if root is None else Path(root)
    raw_path = root / "upstream" / "f1-circuits.geojson"
    if refresh:
        root.joinpath("upstream").mkdir(parents=True,exist_ok=True)
        for name,expected in (("f1-circuits.geojson",SOURCE_SHA256),("LICENSE.md",LICENSE_SHA256)):
            req=Request(f"https://raw.githubusercontent.com/bacinger/f1-circuits/{SOURCE_REVISION}/{name}",
                        headers={"User-Agent":"F1Lab-track-import/1"})
            with urlopen(req,timeout=30) as response:
                payload=response.read(2_000_001)
            if len(payload)>2_000_000 or sha256(payload).hexdigest()!=expected:
                raise ValueError(f"upstream {name} size/checksum mismatch")
            root.joinpath("upstream",name).write_bytes(payload)
    raw = raw_path.read_bytes()
    if sha256(raw).hexdigest()!=SOURCE_SHA256:
        raise ValueError("cached upstream GeoJSON checksum mismatch")
    if sha256(root.joinpath("upstream","LICENSE.md").read_bytes()).hexdigest()!=LICENSE_SHA256:
        raise ValueError("cached upstream license checksum mismatch")
    source=json.loads(raw)
    if not isinstance(source,dict) or source.get("type")!="FeatureCollection" or not isinstance(source.get("features"),list):
        raise ValueError("invalid upstream FeatureCollection")
    if len(source["features"])>200:
        raise ValueError("catalog exceeds import bound")
    overrides_path=root/"overrides.json"
    overrides=json.loads(overrides_path.read_text()) if overrides_path.exists() else {}
    entries, failures=[],[]
    seen=set()
    for feature in source["features"]:
        source_id=str(feature.get("properties",{}).get("id","unknown")) if isinstance(feature,dict) else "unknown"
        try:
            track_id=ALIASES.get(source_id,source_id)
            if not re.fullmatch(r"[a-z0-9_-]{1,60}",track_id) or track_id in seen:
                raise ValueError("invalid or duplicate map id")
            provenance={"source":SOURCE_URI,"revision":SOURCE_REVISION,"license":"MIT",
                "source_sha256":SOURCE_SHA256,"feature_sha256":sha256(json.dumps(feature,sort_keys=True,separators=(",",":")).encode()).hexdigest(),
                "quality":"estimated", "geometry_quality":"unofficial_digitized",
                "assumptions":["Source vertex order and first point retained; direction/start not independently surveyed.",
                    "Local flat metre projection; no elevation or banking.","Width, pit path and racing lines are estimates."]}
            params=dict(overrides.get(source_id,{})); params.update(id=track_id,provenance=provenance)
            geometry=normalize_geojson(feature,params)
            serialized=geometry.to_dict()
            serialized["provenance"]["geometry_sha256"]=sha256(json.dumps(serialized["points"],separators=(",",":")).encode()).hexdigest()
            root.joinpath("cache").mkdir(parents=True,exist_ok=True)
            root.joinpath("cache",f"{track_id}.json").write_text(json.dumps(serialized,separators=(",",":")),encoding="utf-8")
            entries.append({"id":track_id,"name":geometry.name,"length_m":geometry.length_m,
                "source_id":source_id,"location":geometry.metadata.get("location"),"available":True,
                "cache":f"cache/{track_id}.json","provenance":serialized["provenance"]})
            seen.add(track_id)
        except (ValueError,TypeError,KeyError,ZeroDivisionError) as exc:
            failures.append({"source_id":source_id,"error":str(exc),"available":False})
    result={"schema_version":1,"source":SOURCE_URI,"revision":SOURCE_REVISION,
            "source_sha256":SOURCE_SHA256,"license":"MIT","tracks":sorted(entries,key=lambda x:x["name"]),
            "failures":failures,"imported_count":len(entries),"source_count":len(source["features"])}
    root.joinpath("catalog.json").write_text(json.dumps(result,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
    return result


if __name__ == "__main__":
    result=import_catalog()
    print(f"Imported {result['imported_count']}/{result['source_count']} pinned circuits; failures: {result['failures']}")
