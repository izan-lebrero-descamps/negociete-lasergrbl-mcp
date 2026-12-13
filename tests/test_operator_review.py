import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from negociete.gcode import Envelope
from negociete.operator_review import inspect_manifest, write_once, main, config
from negociete.simulator import run, preview, public_summary
from negociete.workspace import Workspace, json_bytes

E=Envelope(0,0,120,60,300,10,300,2)
START=(0,0)
IDENT="1234567890abcdefabcdefab"
SOURCE=(Path(__file__).resolve().parents[1]/"examples"/"sample-zero.nc").read_bytes()
OTHER=SOURCE.replace(b"X12 Y8",b"X13 Y8")

class OperatorReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.ws=Workspace(self.root)
        self.local=self.root/"local.json"
        self.local.write_bytes(json_bytes(dict(limits=vars(E),initial_position_mm=START)))

    def make(self, override=None, rendered=SOURCE):
        r=run(SOURCE.decode(),E,START)
        doc=dict(job_id=IDENT, status="offline_review_only",
                 operator_approval=False,physical_execution=False,summary=public_summary(r),
                 limits=vars(E),gcode_review=self.ws.output("toolpath",".gcode.review.txt",SOURCE),
                 preview=self.ws.output("preview",".svg",preview(run(rendered.decode(),E,START),E)))
        name=self.ws.output(f"handoff-{IDENT}",".json",json_bytes({**doc,**(override or {})}))["file"]
        return Path(name).name

    def arguments(self, name):
        return ["--workspace",str(self.root),"--manifest",name,"--config",str(self.local)]

    def test_preview_and_export_idempotent(self):
        name=self.make()
        job, _, result, data=inspect_manifest(self.ws,name,E,START)
        self.assertEqual(job,IDENT)
        self.assertEqual(result["powered_distance_mm"],0)
        self.assertNotIn(b"EJEMPLO",data)
        dest,new=write_once(self.root/"operator",job,data)
        self.assertTrue(new)
        self.assertEqual(write_once(dest.parent,job,data),(dest,False))
        self.assertFalse(any(self.root.joinpath("outbox").glob("*.nc")))
        dest.write_text("changed")
        with self.assertRaises(ValueError): write_once(dest.parent,job,data)

    def test_integrity(self):
        name=self.make()
        gcode=next(self.root.joinpath("outbox").glob("*.review.txt"))
        gcode.write_bytes(OTHER)
        with self.assertRaisesRegex(ValueError,"huella"): inspect_manifest(self.ws,name,E,START)

    def test_authentication_not_claimed_and_preview_matches(self):
        with self.assertRaisesRegex(ValueError,"aprobación"):
            inspect_manifest(self.ws,self.make({"operator_approval":True}),E,START)
        with self.assertRaisesRegex(ValueError,"no corresponde"):
            inspect_manifest(self.ws,self.make(rendered=OTHER),E,START)

    def test_limits_and_origin(self):
        name=self.make()
        small=Envelope(0,0,8,60,300,10,300,2)
        broad=Envelope(0,0,130,60,300,10,300,2)
        with self.assertRaisesRegex(ValueError,"fuera del área"):
            inspect_manifest(self.ws,name,small,START)
        with self.assertRaisesRegex(ValueError,"más restrictivos"):
            inspect_manifest(self.ws,name,broad,START)
        with self.assertRaisesRegex(ValueError,"no coincide"):
            inspect_manifest(self.ws,name,E,(1,0))

    def test_default_no_export_and_noninteractive_block(self):
        args=self.arguments(self.make())
        with (contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()),
              patch("sys.stdin.isatty",return_value=False)):
            self.assertEqual(main(args),0)
            self.assertEqual(main(args+["--export"]),2)
        self.assertFalse((self.root/"operator").exists())

    def test_interactive_cancel_then_export(self):
        args=self.arguments(self.make())+["--export"]
        output=io.StringIO()
        with (patch("sys.stdin.isatty",return_value=True),
              patch.object(output,"isatty",return_value=True),
              contextlib.redirect_stdout(output)):
            with patch("builtins.input",return_value="NO"):
                self.assertEqual(main(args),1)
                self.assertFalse((self.root/"operator").exists())
            with patch("builtins.input",return_value=f"EXPORTAR {IDENT[-6:]}"):
                self.assertEqual(main(args),0)
        self.assertEqual(len(list((self.root/"operator").glob("*.nc"))),1)
        self.assertIn("No se ha iniciado",output.getvalue())
