"""Photo files: small versions for lists, and deleting."""
import os
import secrets
from pathlib import Path

from flask import current_app
from PIL import Image, ImageOps

SMALL = (400, 300)


def path_of(frame):
    return Path(current_app.config["UPLOADS"]) / frame["image_path"]


def small_path(frame):
    """Made the first time someone asks, so uploading a long scan stays quick."""
    original = path_of(frame)
    small = original.with_name(original.stem + ".small.jpg")
    if not small.exists():
        temporary = small.with_name(f"{small.name}.{secrets.token_hex(4)}")  # two people may ask at once
        with Image.open(original, formats=("JPEG", "PNG")) as im:
            im.draft("RGB", SMALL)
            ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), SMALL).save(temporary, "JPEG", quality=78)
        try:
            os.replace(temporary, small)
        except PermissionError:  # Windows: someone is reading the copy that just won the race
            temporary.unlink(missing_ok=True)
    return small


def delete_files(frame):
    original = path_of(frame)
    original.unlink(missing_ok=True)
    original.with_name(original.stem + ".small.jpg").unlink(missing_ok=True)
