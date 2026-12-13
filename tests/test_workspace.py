from pathlib import Path
import tempfile
import unittest
from negociete.workspace import Workspace

class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.ws=Workspace(self.temp.name)
        self.root=Path(self.temp.name)

    def test_repeat_export_does_not_replace(self):
        a=self.ws.output("example",".txt",b"data")
        p=self.root/a["file"]
        t=p.stat().st_mtime_ns
        self.assertEqual(a,self.ws.output("example",".txt",b"data"))
        self.assertEqual(t,p.stat().st_mtime_ns)
        p.write_bytes(b"evil")
        with self.assertRaises(ValueError): self.ws.output("example",".txt",b"data")

    def test_reserved_and_traversal(self):
        for name in ("../a.svg","a/b.svg","C:a.svg","NUL.svg","COM1.svg"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.ws.read(name,{".svg"})

    def test_symlink_and_bounded_reads(self):
        f=self.root/"inbox"/"a.svg"
        outside=self.root/"b.svg"
        outside.write_bytes(b"12345")
        try: f.symlink_to(outside)
        except (NotImplementedError,OSError): self.skipTest("symlinks not available")
        with self.assertRaises(ValueError): self.ws.read("a.svg",{".svg"})
        f.unlink()
        f.write_bytes(b"12345")
        with self.assertRaises(ValueError): self.ws.read("a.svg",{".svg"},4)
