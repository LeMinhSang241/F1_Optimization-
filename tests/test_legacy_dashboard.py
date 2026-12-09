import importlib.util
from pathlib import Path
import unittest


@unittest.skipUnless(importlib.util.find_spec("streamlit"), "optional Streamlit dependency is not installed")
class TestLegacyDashboard(unittest.TestCase):
    def test_nominal_and_artifact_profiles_render_and_optimize(self):
        from streamlit.testing.v1 import AppTest

        path = Path(__file__).resolve().parents[1] / "thanh_vien_1_algorithm_ga/app.py"
        app = AppTest.from_file(str(path), default_timeout=20).run()
        self.assertEqual(len(app.exception), 0)
        app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 1)
        app.sidebar.selectbox[0].select("Silverstone GP (Anh - 52 vòng)").run()
        app.sidebar.selectbox[1].select("Fitted JSON artifact (origin unverified)").run()
        self.assertEqual(len(app.exception), 0)
        self.assertIn("artifact_silverstone", app.sidebar.caption[0].value)
        self.assertEqual(app.sidebar.slider[0].value, 25.0)
        app.button[0].click().run()
        self.assertEqual(len(app.exception), 0)
        self.assertEqual(len(app.metric), 1)


if __name__ == "__main__":
    unittest.main()