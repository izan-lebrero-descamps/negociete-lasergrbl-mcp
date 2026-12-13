from pathlib import Path
import subprocess
import sys
import unittest

class StdioTests(unittest.TestCase):
    def test_cli_smoke(self):
        root=Path(__file__).resolve().parents[1]
        r=subprocess.run([sys.executable,str(root/"scripts"/"smoke.py")],
                         capture_output=True,text=True,timeout=45)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
        self.assertIn("STDIO OK",r.stdout)
