import tempfile
import unittest
import zlib
from pathlib import Path

from image_uploads import MAX_IMAGE_BYTES, UploadError, store_image


def sample_png() -> bytes:
    def chunk(kind: bytes, content: bytes) -> bytes:
        checksum = zlib.crc32(kind + content) & 0xFFFFFFFF
        return len(content).to_bytes(4, "big") + kind + content + checksum.to_bytes(4, "big")

    header = (1).to_bytes(4, "big") + (1).to_bytes(4, "big") + b"\x08\x02\x00\x00\x00"
    pixels = zlib.compress(b"\x00\xff\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b"")


def sample_jpeg() -> bytes:
    frame = b"\xff\xc0\x00\x11\x08\x00\x01\x00\x01\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01"
    scan = b"\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00\x3f\x00"
    return b"\xff\xd8" + frame + scan + b"\x00\xff\xd9"


class ImageUploadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.upload_directory = Path(self.temp_dir.name) / "uploads"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_valid_png_is_stored_with_generated_name(self) -> None:
        stored_name = store_image(sample_png(), self.upload_directory)
        stored_path = self.upload_directory / stored_name
        self.assertTrue(stored_path.is_file())
        self.assertEqual(stored_path.read_bytes(), sample_png())
        self.assertTrue(stored_name.endswith(".png"))
        self.assertNotIn("..", stored_name)
        self.assertEqual(Path(stored_name).name, stored_name)
        self.assertEqual(stored_path.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.upload_directory.stat().st_mode & 0o777, 0o700)

    def test_valid_jpeg_is_stored(self) -> None:
        data = sample_jpeg()
        stored_name = store_image(data, self.upload_directory)
        self.assertTrue(stored_name.endswith(".jpg"))
        self.assertEqual((self.upload_directory / stored_name).read_bytes(), data)

    def test_invalid_file_format_is_rejected(self) -> None:
        with self.assertRaisesRegex(UploadError, "JPG, JPEG, or PNG"):
            store_image(b"not an image", self.upload_directory)

    def test_oversized_image_is_rejected(self) -> None:
        data = b"\xff\xd8" + b"x" * MAX_IMAGE_BYTES + b"\xff\xd9"
        with self.assertRaisesRegex(UploadError, "too large"):
            store_image(data, self.upload_directory)

    def test_each_upload_gets_a_unique_name(self) -> None:
        first = store_image(sample_png(), self.upload_directory)
        second = store_image(sample_png(), self.upload_directory)
        self.assertNotEqual(first, second)
        self.assertEqual(len(list(self.upload_directory.iterdir())), 2)


if __name__ == "__main__":
    unittest.main()
