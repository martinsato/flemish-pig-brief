from pathlib import Path
import tempfile
import unittest
from scripts.stage_dashboard import stage, DATA, R_FILES


class StageTests(unittest.TestCase):
    def test_only_allowlisted_runtime_files(self):
        with tempfile.TemporaryDirectory() as root:
            source=Path(root)/"repo";dest=Path(root)/"export"
            for rel in ["app.R","www/dashboard.css","data/raw/secret.json",".env",
                        *(f"R/{n}" for n in R_FILES),*(f"data/clean/{n}" for n in DATA)]:
                p=source/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_text("test")
            stage(source,dest)
            self.assertFalse((dest/"data/raw").exists())
            self.assertFalse((dest/".env").exists())
            self.assertEqual(len([p for p in dest.rglob("*") if p.is_file()]),len(DATA)+len(R_FILES)+2)
            with self.assertRaises(FileExistsError): stage(source,dest)
            (source/"data/clean/weather_forecast.csv").unlink()
            with self.assertRaises(ValueError): stage(source,Path(root)/"missing")
