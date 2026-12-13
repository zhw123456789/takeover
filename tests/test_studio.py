"""Offline demo regression tests. No Blender jobs or writes to project files."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import studio as st


class TestStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), st.H)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, url, status=200, method="GET", body=None, **headers):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=15)
        try:
            conn.request(method, url, body=body, headers=headers)
            r = conn.getresponse()
            data = r.read()
            self.assertEqual(r.status, status, url)
            return data
        finally:
            conn.close()

    def test_entry_and_legacy_links(self):
        self.assertIn(b"home.js", self.request("/"))
        self.assertIn(b"app.js", self.request("/?p=chase"))
        for page in ("design", "build", "cut"):
            self.assertIn(b"studio.css", self.request("/" + page))
        self.request("/edit?p=chase", 302)

    def test_example_views(self):
        projects = {x["id"]: x for x in json.loads(self.request("/api/projects"))}
        for pid in ("chase", "inn_fight", "street_chase"):
            self.request(projects[pid]["poster"], method="HEAD")
            self.request(f"/projects/{pid}/world_render.json", method="HEAD")
            for view in ("set", "motion", "design"):
                data = json.loads(self.request(f"/api/p/{pid}/{view}"))
                self.assertTrue(data)
            self.assertEqual(len(data["panels"]), projects[pid]["cuts"])
            for panel in data["panels"]:
                self.assertTrue(panel["has_img"], panel["shot"])
                self.request(panel["img"], method="HEAD")

    def test_chase_edit(self):
        data = json.loads(self.request("/api/p/chase"))
        tl = data["timeline"]
        self.assertEqual(tl["total_frames"], 360)
        self.assertEqual(len(tl["segments"]), 14)
        split = [s for s in tl["segments"] if s.get("split")]
        self.assertEqual(len(split), 2)
        for segment in split:
            self.assertEqual(len(segment["panels"]["progress"]), segment["screen_frames"])
            tracks = []
            for shot in segment["split"]["shots"]:
                frames = json.loads(self.request(f"/projects/chase/out/{shot}/track.json"))["frames"]
                tracks.append([f["w"] for f in frames if segment["in"] <= f["w"] < segment["out"]])
            self.assertEqual(len(tracks[0]), segment["screen_frames"])
            self.assertEqual(tracks[0], tracks[1])
        curve = split[-1]["panels"]["progress"]
        self.assertLess(curve[0], max(curve))
        self.assertLess(curve[-1], max(curve))

    def test_named_events(self):
        view = st.board_view("chase")
        self.assertEqual(view["times"], [0, 4.25, 9.12, 9.42, 9.88])
        self.assertEqual({p["beat"] for p in view["panels"]}, set(range(5)))

    def test_readme_navigation(self):
        nav = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
        self.request("/", **nav)
        self.request("/cut?p=chase&play=cut&frame=75", **nav)
        self.request("/api/projects", 403, **nav)
        self.request("/api/new", 403, method="POST", body="{}", **nav)
        self.request("/", 403, **dict(nav, **{"Sec-Fetch-Dest": "iframe"}))
        self.request("/", 403, Host="example.invalid", **nav)
        self.request("/", 403, Origin="https://example.invalid", **nav)

    def test_local_boundaries(self):
        for url in ("/projects/chase/story.json", "/projects/chase/promo/", "/verify/log.jsonl", "/ui/"):
            for method in ("GET", "HEAD"):
                self.request(url, 404, method=method)
        self.request("/api/p/missing/design", 404)
        self.request("/api/p/chase/ops", 403, method="POST", body="{}", Origin="https://example.invalid")
        self.request("/api/new", 415, method="POST", body="{}")

    def test_styled_export_uses_director(self):
        from unittest.mock import patch
        from tools.edit import animatic
        project = ROOT / "projects/chase"
        with patch("tools.director.cmd_sample", return_value=0) as sample:
            animatic(project)
            sample.assert_called_once_with(project, ["--name", "studio", "--res", "640x360", "--samples", "12"],
                                           output=project / "out/edit/animatic.mp4")

    def test_seeking_without_bundled_video(self):
        # Byte ranges work on any binary file. Exercise the local player route
        # without downloading a movie or shipping generated footage.
        from unittest.mock import patch
        fixture = ROOT / "projects/chase/out/C_Close/keys/000020.png"
        with patch.object(st, "DEMO", fixture):
            self.assertEqual(self.request("/demo/chase.mp4", 206, Range="bytes=100-115"),
                             fixture.read_bytes()[100:116])

    def test_home_camera_pair(self):
        home = self.request("/").decode()
        self.request("/ui/beam.js", method="HEAD")
        self.assertIn("TAKE//OVER", home)
        self.assertIn("frame=75", home)
        for camera in ("C_Close", "C_Reverse__S2s1"):
            path = f"/projects/chase/out/{camera}"
            self.request(path + "/keys/000020.png", method="HEAD")
            track = json.loads(self.request(path + "/track.json"))
            self.assertEqual(track["frames"][20]["w"], 75)


if __name__ == "__main__":
    unittest.main()
