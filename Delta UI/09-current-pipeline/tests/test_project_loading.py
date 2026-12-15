"""Project file errors should reach the Qt error dialog as ProjectError."""

from pathlib import Path
import json
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline/Gui"))
import project_manager as pm


class ProjectLoadingTests(unittest.TestCase):
    def test_invalid_project_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "project.json"
            for content in (b"[]", b"null", b"{", b"\xff"):
                with self.subTest(content=content):
                    path.write_bytes(content)
                    with self.assertRaisesRegex(pm.ProjectError, "project.json"):
                        pm.load_project(folder)

    def test_directory_in_place_of_file(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "project.json").mkdir()
            with self.assertRaisesRegex(pm.ProjectError, "project.json"):
                pm.load_project(folder)

    def test_rejects_nested_recording_before_creating_output(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(pm.ProjectError, "outside"):
                pm.create_project(folder, "hold", folder, "ros2_bag")
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_names_are_single_components(self):
        for name in ("../hold", r"hold\scan", "", "hold*"):
            with self.subTest(name=name), self.assertRaises(pm.ProjectError):
                pm._dated_id(name)

    def test_valid_json_with_invalid_project_structure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "project.json"
            data = {"schema_version": pm.SCHEMA_VERSION, "compartment": "hold"}
            for changes in ({}, {"baseline": {"stages": []}}, {"scans": None}):
                path.write_text(json.dumps(data | changes), encoding="utf-8")
                with self.assertRaisesRegex(pm.ProjectError, "project.json"):
                    pm.load_project(folder)

    def test_invalid_sensor_files_do_not_break_selection(self):
        import pipeline_core as core

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "metadata.yaml"
            for value in (b"\xff", b"[]", b"data: 123", b"rosbag2_bagfile_information: [1]"):
                path.write_bytes(value)
                self.assertIsNone(core.inspect_rosbag_topics(folder))
                self.assertIsNone(core.read_kiss_icp_min_range(path))
