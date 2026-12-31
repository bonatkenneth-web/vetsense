"""Conservative technical image checks for the local poultry workflow."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from training.dataset_pipeline import inspect_image


MIN_IMAGE_EDGE = 256
MAX_ASPECT_RATIO = 4.0


def assess_image_quality(image_path: Path) -> dict[str, Any]:
    """Check file integrity and dimensions; visual blur/light are not measured."""
    info = inspect_image(image_path)
    if info["error"]:
        return {
            "status": "unsupported",
            "width": None,
            "height": None,
            "checks": ["Image file is not a readable supported JPEG or PNG."],
            "limitations": ["Image quality could not be assessed."],
        }

    width, height = int(info["width"]), int(info["height"])
    checks = ["Image file integrity passed."]
    limitations = ["Blur, focus, lighting, occlusion, and whether the relevant body area is visible were not assessed."]
    if min(width, height) < MIN_IMAGE_EDGE:
        status = "retake_needed"
        checks.append(f"Image edge is below the {MIN_IMAGE_EDGE}px minimum for this prototype.")
    elif max(width, height) / min(width, height) > MAX_ASPECT_RATIO:
        status = "retake_needed"
        checks.append("Image aspect ratio is unusually narrow for this workflow.")
    else:
        status = "usable"
        checks.append("Basic file-integrity and dimension checks passed; visual quality still needs human review.")
    return {
        "status": status,
        "width": width,
        "height": height,
        "checks": checks,
        "limitations": limitations,
    }
