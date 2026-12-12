"""Input and output revision stamps for the reproducible stage-10 snapshot."""
from __future__ import annotations

import hashlib
import json
import pathlib

SNAPSHOT_SCHEMA = "stage10-snapshot-v1"
OUTPUT_PATHS = (
    "data/processed/sites.csv",
    "data/processed/sites.geojson",
    "data/processed/provenance.csv",
)
SOURCE_CODE = (
    "scripts/01_download_eia.py",
    "scripts/02_download_ghgrp.py",
    "scripts/03_download_hifld.py",
    "scripts/04_verify_lines.py",
    "scripts/10_build_sites.py",
    "scripts/common.py",
    "scripts/grid.py",
    "scripts/record_helpers.py",
    "scripts/revisions.py",
)
RAW_MANIFEST = "data/raw/MANIFEST.csv"


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def file_sha256(path: pathlib.Path) -> str:
    return sha256_bytes(path.read_bytes())


def source_inputs(root: pathlib.Path) -> dict[str, str]:
    paths = [root / name for name in SOURCE_CODE]
    curated = root / "data/curated"
    if not curated.is_dir():
        raise FileNotFoundError(f"Missing curated source directory: {curated}")
    paths.extend(p for p in curated.rglob("*") if p.is_file())
    paths.append(root / RAW_MANIFEST)
    result = {}
    for path in sorted(paths, key=lambda p: p.relative_to(root).as_posix()):
        if not path.is_file():
            raise FileNotFoundError(f"Missing stage-10 source input: {path}")
        result[path.relative_to(root).as_posix()] = file_sha256(path)
    return result


def _revision(mapping: dict[str, str]) -> str:
    payload = "".join(f"{name}\0{digest}\n" for name, digest in sorted(mapping.items()))
    return sha256_bytes(payload.encode("utf-8"))


def output_hashes(root: pathlib.Path) -> dict[str, str]:
    return {name: file_sha256(root / name) for name in OUTPUT_PATHS}


def write_stage10_snapshot(root: pathlib.Path) -> dict:
    inputs = source_inputs(root)
    outputs = output_hashes(root)
    input_revision = _revision(inputs)
    output_revision = _revision(outputs)
    snapshot_revision = _revision({"input_revision": input_revision, "output_revision": output_revision})
    document = {
        "schema_version": SNAPSHOT_SCHEMA,
        "input_revision": input_revision,
        "output_revision": output_revision,
        "snapshot_revision": snapshot_revision,
        "inputs": inputs,
        "outputs": outputs,
    }
    path = root / "data/processed/stage10_snapshot.json"
    path.write_text(json.dumps(document, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    return document


def validate_stage10_snapshot(root: pathlib.Path) -> dict:
    path = root / "data/processed/stage10_snapshot.json"
    if not path.is_file():
        raise ValueError("Missing data/processed/stage10_snapshot.json; rerun scripts/10_build_sites.py")
    document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema_version") != SNAPSHOT_SCHEMA:
        raise ValueError("Unsupported stage-10 snapshot schema; rerun scripts/10_build_sites.py")
    inputs = source_inputs(root)
    outputs = output_hashes(root)
    expected_input_revision = _revision(inputs)
    expected_output_revision = _revision(outputs)
    expected_snapshot_revision = _revision({"input_revision": expected_input_revision, "output_revision": expected_output_revision})
    if document.get("inputs") != inputs or document.get("input_revision") != expected_input_revision:
        raise ValueError("Stage-10 inputs changed since data/processed was built; rerun scripts/10_build_sites.py")
    if document.get("outputs") != outputs or document.get("output_revision") != expected_output_revision:
        raise ValueError("Stage-10 outputs changed since their snapshot was recorded; rerun scripts/10_build_sites.py")
    if document.get("snapshot_revision") != expected_snapshot_revision:
        raise ValueError("Stage-10 snapshot revision is invalid; rerun scripts/10_build_sites.py")
    return document
