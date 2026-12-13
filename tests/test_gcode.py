import unittest
from negociete.gcode import Envelope, inspect
from negociete.simulator import run

E=Envelope(0,0,410,400,300,10,300,2)
P="M5\nG21\nG90\nG94\n"
BASE=P+"G0 X2 Y2\nM4 S0\nG1 X12 Y2 F120 S3\nM5\n"

class ParserTests(unittest.TestCase):
    def test_distance_time_bounds(self):
        r=run(BASE,E)
        self.assertAlmostEqual(r["ideal_seconds"],5.566,places=3)
        self.assertEqual(r["bounds_mm"],[0,0,12,2])
        self.assertEqual(r["powered_distance_mm"],10)
        self.assertFalse(r["physical_origin_verified"])
        self.assertFalse(r["executed"])

    def test_fail_closed(self):
        for block in ("$H","$32=0","$X","?","~","!","M3","M4","M4 S1","G91","G20","G93",
                      "G92 X0","G53 X0","G2 X12 Y2 I2","G1 X2 Y2 Z1 F120","G0X411Y0",
                      "G1 X0 Y-1 F120","G1 X1 X2 F120","X10 Y10","G1 X10 Y10","G0 X1; arbitrary\x18",
                      "G1 X2 Y2 F0","M4 S0\nG1 X2 Y2 F120 S11","M4 S0\nG1 X2 Y2 F120 S0.1",
                      "M4 S0\nG0 X5 Y5","M4 S0\nG1 X2 Y2 F120","G1 X3 Y3 F120 S0","G1 X3 Y3 FNaN",
                      "M4 S0\nG1 X2 Y2 F120 S1","G1 X3 Y3 F301","G0 X0.00001 Y0"):
            with self.subTest(block=block), self.assertRaises(ValueError):
                if "\x18" in block:
                    # Realtime bytes are unsafe even inside a GRBL comment if sent unstripped.
                    inspect(P+"G0 X2 Y2\n"+block+"\nM5",E)
                else:
                    inspect(P+"G0 X2 Y2\n"+block+"\nM5",E)

    def test_repeated_exact_path(self):
        body="G0 X2 Y2\nM4 S0\nG1 X12 Y2 F120 S3\nM5\n"
        self.assertEqual(inspect(P+body*2,E)["max_exact_segment_repeats"],2)
        with self.assertRaises(ValueError): inspect(P+body*3,E)

    def test_assumed_start_outside(self):
        with self.assertRaises(ValueError): inspect(BASE,E,(-1,5))

    def test_requires_modes_and_shutdown(self):
        for src in (BASE.replace("G94\n",""),BASE.replace("M5\n","",1),BASE.rsplit("M5",1)[0]):
            with self.assertRaises(ValueError): inspect(src,E)

    def test_comments_removed(self):
        r=inspect(BASE.replace("M5\n","M5 ; removed\n"),E)
        self.assertNotIn("removed",r["normalized"])

    def test_invalid_limits(self):
        for v in (float("nan"),float("inf"),410.01):
            with self.assertRaises(ValueError): Envelope(0,0,v,400,10,10,10,2)
