import hashlib
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from f1lab.tracks import TrackCatalog, TrackGeometry, normalize_geojson, project_to_track
from f1lab.tracks.catalog import track_from_scenario
from f1lab.tracks.importer import DEFAULT_ROOT, SOURCE_REVISION, SOURCE_SHA256, import_catalog


class TrackImportTests(unittest.TestCase):
    def test_pinned_source_and_offline_full_catalog(self):
        self.assertEqual(hashlib.sha256((DEFAULT_ROOT/'upstream/f1-circuits.geojson').read_bytes()).hexdigest(),SOURCE_SHA256)
        with patch('urllib.request.urlopen',side_effect=AssertionError('network forbidden')):
            catalog=TrackCatalog()
            self.assertEqual(len(catalog.list_tracks()),40)
            self.assertEqual(catalog.validate()['count'],40)
            for entry in catalog.list_tracks():
                track=catalog.get_track(entry['id'])
                self.assertEqual(track.points[0],track.points[-1])
                self.assertGreater(track.length_m,1000)
                self.assertTrue(all(math.isfinite(k) for k in track.curvature))
                self.assertEqual(track.provenance['revision'],SOURCE_REVISION)
                self.assertEqual(track.provenance['license'],'MIT')
                self.assertEqual(track.pit_path['quality'],'estimated')
                self.assertEqual(track.metadata['direction_quality'],'source_order_unverified')
        self.assertEqual(TrackCatalog().get_track('it-1922').id,'monza')

    def test_import_reproducible_cached_no_network(self):
        with TemporaryDirectory() as tmp:
            import shutil
            root=Path(tmp)
            shutil.copytree(DEFAULT_ROOT/'upstream',root/'upstream')
            first=import_catalog(root=root)
            before=(root/'catalog.json').read_bytes()
            second=import_catalog(root=root)
            self.assertEqual(first,second)
            self.assertEqual(before,(root/'catalog.json').read_bytes())
            self.assertEqual(first['failures'],[])
            self.assertEqual(len(TrackCatalog(root).list_tracks()),40)
            (root/'upstream/f1-circuits.geojson').write_text('{}')
            with self.assertRaisesRegex(ValueError,'checksum'):
                import_catalog(root=root)
            with self.assertRaisesRegex(ValueError,'revision'):
                import_catalog('master',root=root)

    def test_unknown_and_tampered_map_rejected(self):
        catalog=TrackCatalog()
        for value in ('does_not_exist','../monza','Monza',None):
            with self.assertRaises(ValueError):
                catalog.get_track(value)
        with TemporaryDirectory() as tmp:
            import shutil
            root=Path(tmp)
            shutil.copytree(DEFAULT_ROOT,root,dirs_exist_ok=True)
            payload=json.loads((root/'cache/monza.json').read_text())
            payload['points'][2][0]+=1
            (root/'cache/monza.json').write_text(json.dumps(payload))
            with self.assertRaisesRegex(ValueError,'checksum'):
                TrackCatalog(root).get_track('monza')

    def test_geojson_validation_and_topological_projection(self):
        # Figure-eight crossing: previous arc selects branch, never nearest-global jump.
        points=tuple((100*math.sin(2*math.pi*i/200),80*math.sin(4*math.pi*i/200)) for i in range(200))
        track=TrackGeometry('eight','Eight',points+(points[0],))
        crossing=track.s_m[100]
        projection=project_to_track((0.,0.),crossing+5,track,window_m=40)
        self.assertLess(abs(projection['progress_m']-crossing),.01)
        self.assertGreater(projection['progress_m'],track.length_m*.4)
        feature={'type':'Feature','properties':{'id':'test','Name':'Test'},'geometry':{'type':'Polygon','coordinates':[]}}
        with self.assertRaises(ValueError):
            normalize_geojson(feature)
        feature['geometry']={'type':'LineString','coordinates':[[0,0],[.01,0],[.01,.01],[0,.01],[0,0]]}
        normalized=normalize_geojson(feature)
        self.assertGreater(normalized.length_m,4000)
        feature['geometry']['coordinates'][1]=[float('nan'),0]
        with self.assertRaises(ValueError):
            normalize_geojson(feature)

    def test_custom_sandbox_is_synthetic_and_closed(self):
        payload={'id':'custom_preview','name':'Sandbox','points':[[0,0],[200,0],[200,200],[0,200],[0,0]],
                 'provenance':{'calibrated':True}}
        track=track_from_scenario({'track_id':'custom_preview','track_geometry':payload})
        self.assertEqual(track.provenance['quality'],'synthetic')
        self.assertFalse(track.provenance['calibrated'])
        self.assertAlmostEqual(track.length_m,800)
        payload['points']=payload['points'][:-1]
        with self.assertRaises(ValueError):
            track_from_scenario({'track_id':'custom_preview','track_geometry':payload})


if __name__=='__main__':
    unittest.main()
