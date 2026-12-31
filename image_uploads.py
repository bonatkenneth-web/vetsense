"""Validate and store uploaded JPG and PNG images without trusting filenames."""

from __future__ import annotations

import uuid
import os
import zlib
from pathlib import Path


MAX_IMAGE_BYTES = 8 * 1024 * 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_IMAGE_PIXELS = 25_000_000
MAX_DECOMPRESSED_PNG_BYTES = 128 * 1024 * 1024


class UploadError(ValueError):
    """Raised when an image upload fails validation or storage."""


def _image_extension(data: bytes) -> str:
    """Return an extension only when the file has a supported image signature."""
    if data.startswith(PNG_SIGNATURE):
        _validate_png(data)
        return ".png"
    if data.startswith(b"\xff\xd8"):
        _validate_jpeg(data)
        return ".jpg"
    raise UploadError("Upload a JPG, JPEG, or PNG image.")


def _validate_png(data: bytes) -> None:
    offset = len(PNG_SIGNATURE)
    saw_header = False
    saw_data = False
    saw_end = False
    compressed = bytearray()
    while offset + 12 <= len(data):
        length = int.from_bytes(data[offset : offset + 4], "big")
        chunk_type = data[offset + 4 : offset + 8]
        chunk_end = offset + 12 + length
        if length > MAX_IMAGE_BYTES or chunk_end > len(data):
            raise UploadError("The PNG file is incomplete or invalid.")
        chunk_data = data[offset + 8 : offset + 8 + length]
        expected_crc = int.from_bytes(data[offset + 8 + length : chunk_end], "big")
        if zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF != expected_crc:
            raise UploadError("The PNG file is incomplete or invalid.")
        if not saw_header:
            if chunk_type != b"IHDR" or length != 13:
                raise UploadError("The PNG file is incomplete or invalid.")
            width = int.from_bytes(chunk_data[:4], "big")
            height = int.from_bytes(chunk_data[4:8], "big")
            if not width or not height or width * height > MAX_IMAGE_PIXELS:
                raise UploadError("The PNG dimensions are invalid or too large.")
            saw_header = True
        elif chunk_type == b"IDAT":
            saw_data = True
            compressed.extend(chunk_data)
        elif chunk_type == b"IEND":
            if length != 0 or not saw_data or chunk_end != len(data):
                raise UploadError("The PNG file is incomplete or invalid.")
            saw_end = True
            break
        offset = chunk_end
    if not saw_header or not saw_data or not saw_end:
        raise UploadError("The PNG file is incomplete or invalid.")
    try:
        inflater = zlib.decompressobj()
        inflated = inflater.decompress(bytes(compressed), MAX_DECOMPRESSED_PNG_BYTES + 1)
    except zlib.error as error:
        raise UploadError("The PNG image data is invalid.") from error
    if len(inflated) > MAX_DECOMPRESSED_PNG_BYTES or inflater.unconsumed_tail or not inflater.eof:
        raise UploadError("The PNG image data is invalid or too large.")


def _validate_jpeg(data: bytes) -> None:
    offset = 2
    saw_frame = False
    saw_scan = False
    while offset < len(data) - 2:
        if data[offset] != 0xFF:
            raise UploadError("The JPEG file is incomplete or invalid.")
        while offset < len(data) and data[offset] == 0xFF:
            offset += 1
        if offset >= len(data):
            break
        marker = data[offset]
        offset += 1
        if marker == 0xD9:
            break
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if offset + 2 > len(data):
            break
        segment_length = int.from_bytes(data[offset : offset + 2], "big")
        if segment_length < 2 or offset + segment_length > len(data):
            break
        segment = data[offset + 2 : offset + segment_length]
        if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF}:
            if len(segment) < 6:
                raise UploadError("The JPEG file is incomplete or invalid.")
            height = int.from_bytes(segment[1:3], "big")
            width = int.from_bytes(segment[3:5], "big")
            if not width or not height or width * height > MAX_IMAGE_PIXELS:
                raise UploadError("The JPEG dimensions are invalid or too large.")
            saw_frame = True
        if marker == 0xDA:
            saw_scan = True
            break
        offset += segment_length
    if not saw_frame or not saw_scan or not data.endswith(b"\xff\xd9"):
        raise UploadError("The JPEG file is incomplete or invalid.")


def store_image(data: bytes, upload_directory: Path) -> str:
    """Validate and write an image under a unique generated name.

    Returns a path relative to the configured upload directory. The original
    client filename is intentionally ignored.
    """
    if not data:
        raise UploadError("Choose an image before submitting the case.")
    if len(data) > MAX_IMAGE_BYTES:
        raise UploadError("The image is too large. Maximum size is 8 MB.")

    extension = _image_extension(data)
    upload_directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = upload_directory.resolve()
    directory.chmod(0o700)

    for _ in range(5):
        filename = f"{uuid.uuid4().hex}{extension}"
        destination = directory / filename
        try:
            file_descriptor = os.open(
                destination,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                0o600,
            )
            with os.fdopen(file_descriptor, "wb") as image_file:
                image_file.write(data)
            return filename
        except FileExistsError:
            continue
    raise UploadError("Could not create a unique image filename. Please try again.")
