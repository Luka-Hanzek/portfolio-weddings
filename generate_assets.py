#!/usr/bin/env python3
"""Generate responsive web previews for the wedding portfolio.

Scans images/ and writes 800px and 1600px WebP previews plus a 1600px JPEG
fallback into assets/vjencanje/. Images narrower than a target width are never
upscaled.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image, ImageOps

SOURCE_DIR = Path("images")
OUTPUT_DIR = Path("assets/vjencanje")
MANIFEST_PATH = Path("assets/manifest.json")
WIDTHS = (800, 1600)
JPEG_QUALITY = 82
WEBP_QUALITY = 80
WEBP_METHOD = 6
SUPPORTED_SUFFIXES = {".jpg", ".jpeg", ".png"}


def prepare_image(path: Path) -> Image.Image:
    image = Image.open(path)
    image = ImageOps.exif_transpose(image)

    if image.mode in ("RGBA", "LA") or "transparency" in image.info:
        image = image.convert("RGBA")
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        return background

    return image.convert("RGB")


def output_paths(stem: str) -> dict[int, dict[str, Path]]:
    paths: dict[int, dict[str, Path]] = {}
    for width in WIDTHS:
        paths[width] = {"webp": OUTPUT_DIR / f"{stem}-{width}.webp"}
    paths[max(WIDTHS)]["jpg"] = OUTPUT_DIR / f"{stem}-{max(WIDTHS)}.jpg"
    return paths


def is_current(source: Path, outputs: list[Path]) -> bool:
    if not all(path.exists() for path in outputs):
        return False
    source_mtime = source.stat().st_mtime
    return all(path.stat().st_mtime >= source_mtime for path in outputs)


def resize_to_width(image: Image.Image, width: int) -> Image.Image:
    target_width = min(width, image.width)
    if target_width == image.width:
        return image.copy()
    target_height = round(image.height * target_width / image.width)
    return image.resize((target_width, target_height), Image.Resampling.LANCZOS)


def manifest_entry(source: Path, size: tuple[int, int]) -> dict:
    stem = source.stem
    paths = output_paths(stem)
    source_width, source_height = size
    largest = max(WIDTHS)
    return {
        "name": stem,
        "original": {"width": source_width, "height": source_height},
        "variants": {
            str(width): {
                "webp": paths[width]["webp"].as_posix(),
                "width": min(width, source_width),
                "height": round(source_height * min(width, source_width) / source_width),
            }
            for width in WIDTHS
        },
        "fallback": paths[largest]["jpg"].as_posix(),
    }


def generate(source: Path, force: bool) -> tuple[dict, bool]:
    paths = output_paths(source.stem)
    all_outputs = [path for variant in paths.values() for path in variant.values()]

    if not force and is_current(source, all_outputs):
        with Image.open(source) as opened:
            size = ImageOps.exif_transpose(opened).size
        return manifest_entry(source, size), False

    image = prepare_image(source)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for width, variant in paths.items():
        resized = resize_to_width(image, width)
        resized.save(
            variant["webp"],
            "WEBP",
            quality=WEBP_QUALITY,
            method=WEBP_METHOD,
        )
        if "jpg" in variant:
            resized.save(
                variant["jpg"],
                "JPEG",
                quality=JPEG_QUALITY,
                optimize=True,
                progressive=True,
            )

    return manifest_entry(source, image.size), True


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate previews even when they are newer than the source.",
    )
    args = parser.parse_args()

    if not SOURCE_DIR.is_dir():
        print(f"Source directory not found: {SOURCE_DIR}", file=sys.stderr)
        return 1

    sources = sorted(
        path
        for path in SOURCE_DIR.iterdir()
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES
    )
    if not sources:
        print(f"No images found in {SOURCE_DIR}", file=sys.stderr)
        return 1

    images = []
    created = 0
    for source in sources:
        entry, was_created = generate(source, args.force)
        images.append(entry)
        if was_created:
            created += 1
            print(f"generated: {source.name}")
        else:
            print(f"up-to-date: {source.name}")

    manifest = [{"name": "vjencanje", "images": images}]
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    print(f"Done. {created} generated, {len(images) - created} up-to-date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
