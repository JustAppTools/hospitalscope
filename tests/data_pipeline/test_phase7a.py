import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from data_pipeline.phase7a.inputs import protocol
from data_pipeline.phase7a.release import archive, promote
from data_pipeline.sources import PipelineError


class PilotPublicationTests(unittest.TestCase):
    def test_protocol_preserves_state_codes_and_explicit_pilot_coverage(self):
        specification, sha256 = protocol()
        self.assertEqual(set(specification["states"]), {"48", "40", "22"})
        self.assertEqual(specification["states"]["22"]["county_plural"], "parishes")
        self.assertEqual(len(sha256), 64)

    def test_immutable_selection_can_roll_back_and_leaves_active_pointer_on_failure(
        self,
    ):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            site = path / "site"
            site.mkdir()
            vault = path / "vault"
            (site / "index.html").write_text("Texas baseline", encoding="utf-8")
            original = archive(site, vault)
            promote(vault, original)
            (site / "index.html").write_text("Three-state pilot", encoding="utf-8")
            pilot = archive(site, vault)
            self.assertNotEqual(pilot, original)
            self.assertEqual(pilot, archive(site, vault))
            promote(vault, pilot)
            promote(vault, original)
            (vault / "bundles" / pilot / "site" / "index.html").write_text("tampered")
            with self.assertRaises(PipelineError):
                promote(vault, pilot)
            with self.assertRaises(PipelineError):
                promote(vault, "../../private")
            self.assertEqual(
                json.loads((vault / "current.json").read_text())["version"], original
            )


if __name__ == "__main__":
    unittest.main()
