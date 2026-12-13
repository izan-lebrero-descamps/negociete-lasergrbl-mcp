import io
import unittest
from pathlib import Path

from PIL import Image

from negociete.design import image_variant, read_image, read_svg

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def svg(elements, dims='width="50mm" height="20mm" viewBox="0 0 50 20"'):
    return f'<svg xmlns="http://www.w3.org/2000/svg" {dims}>{elements}</svg>'.encode()


class SVGTests(unittest.TestCase):
    def test_examples_are_scaled_and_closed(self):
        w, h, paths = read_svg((EXAMPLES / "sample.svg").read_bytes())
        self.assertEqual((w, h), (50.0, 20.0))
        self.assertEqual(paths[0], [(1.0, 1.0), (49.0, 1.0), (49.0, 19.0), (1.0, 19.0), (1.0, 1.0)])
        self.assertEqual(paths[1][0], paths[1][-1])
        self.assertNotEqual(paths[2][0], paths[2][-1])

    def test_xml_declaration_and_line(self):
        source = b'<?xml version="1.0" encoding="UTF-8"?>' + svg(
            '<line x1="0" y1="0" x2="50" y2="20"/>'
        )
        self.assertEqual(read_svg(source)[2], [[(0.0, 0.0), (50.0, 20.0)]])

    def test_rejects_noncanonical_size(self):
        for dims in [
            'width="50" height="20" viewBox="0 0 50 20"',
            'width="50mm" height="20mm" viewBox="1 0 50 20"',
            'width="50mm" height="20mm" viewBox="0 0 500 200"',
            'width="500mm" height="20mm" viewBox="0 0 500 20"',
        ]:
            with self.subTest(dims=dims), self.assertRaises(ValueError):
                read_svg(svg('<rect width="1" height="1"/>', dims))

    def test_rejects_non_supported_or_outside_geometry(self):
        for element in [
            '<rect x="49" width="2" height="1"/>',
            '<rect width="2" height="0"/>',
            '<line x1="0" y1="0" x2="0" y2="0"/>',
            '<rect width="2" height="1" transform="translate(2 3)"/>',
            '<rect width="1" height="1" style="fill:none"/>',
            '<rect xmlns="urn:other" width="1" height="1"/>',
            '<image href="https://example.test/1.png"/>',
            '<g><rect width="1" height="1"/></g>',
            '<path d="M0 0 C0 1 1 2 3 4"/>',
            '<polyline points="0,,0 3,4"/>',
            '<polygon points="0,0 1,1 0,0"/>',
            '<text>Danger</text>',
            '',
        ]:
            with self.subTest(element=element), self.assertRaises(ValueError):
                read_svg(svg(element))

    def test_rejects_non_utf8_dtd_entities_pi(self):
        for source in [
            b'<!DOCTYPE svg SYSTEM "file:///tmp/fictional">' + svg('<rect width="1" height="1"/>'),
            b'<?xml-stylesheet href="remote"?>' + svg('<rect width="1" height="1"/>'),
            svg('<rect width="&#49;" height="1"/>'),
            svg('<rect width="1" height="1"/>').decode().encode("utf-16"),
        ]:
            with self.subTest(source=source[:60]), self.assertRaises(ValueError):
                read_svg(source)

    def test_rejects_excessive_geometry(self):
        data = svg('<rect width="1" height="1"/>' * 2001)
        with self.assertRaisesRegex(ValueError, "máximo de puntos"):
            read_svg(data)


class RasterTests(unittest.TestCase):
    def test_example_and_variants(self):
        img = read_image((EXAMPLES / "sample.png").read_bytes())
        self.assertEqual(img.size, (160, 96))
        with Image.open(io.BytesIO(image_variant(img, "grayscale"))) as converted:
            self.assertEqual(converted.mode, "L")
        with Image.open(io.BytesIO(image_variant(img, "dither"))) as converted:
            self.assertEqual(converted.mode, "1")
            self.assertEqual({color for _, color in converted.getcolors(maxcolors=2)}, {0, 255})
        with Image.open(io.BytesIO(image_variant(img, "resize", 20, 12))) as converted:
            self.assertEqual(converted.size, (20, 12))

    def test_transparent_black_becomes_white(self):
        img = Image.new("RGBA", (2, 1))
        img.putpixel((1, 0), (0, 0, 0, 255))
        with Image.open(io.BytesIO(image_variant(img, "grayscale"))) as converted:
            self.assertEqual((converted.getpixel((0, 0)), converted.getpixel((1, 0))), (255, 0))

    def test_import_jpeg_and_rejects_other_formats(self):
        source = Image.new("RGB", (4, 4))
        for kind in ("JPEG", "GIF"):
            with self.subTest(kind=kind):
                raw = io.BytesIO()
                source.save(raw, format=kind)
                if kind == "JPEG":
                    self.assertEqual(read_image(raw.getvalue()).mode, "RGBA")
                else:
                    with self.assertRaises(ValueError):
                        read_image(raw.getvalue())

    def test_raster_rejects_invalid_size_and_animation(self):
        sample = read_image((EXAMPLES / "sample.png").read_bytes())
        for size in [(0, 4), (6000, 1), (3000, 3000), (True, 1)]:
            with self.subTest(size=size), self.assertRaises(ValueError):
                image_variant(sample, "resize", *size)
        raw = io.BytesIO()
        frame = Image.new("RGB", (4, 4), "black")
        frame.save(raw, format="PNG", save_all=True, append_images=[Image.new("RGB", (4, 4), "white")])
        with self.assertRaisesRegex(ValueError, "animadas"):
            read_image(raw.getvalue())


if __name__ == "__main__":
    unittest.main()
