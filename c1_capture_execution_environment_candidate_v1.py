"""CANDIDATE: review before operator execution; no production authorization."""
import sys

if not sys.flags.isolated or not sys.dont_write_bytecode:
    print("STOP: isolated_no_bytecode_required")
    raise SystemExit(2)

import argparse
import hashlib
import json
import os
import platform
import re
import struct
from pathlib import Path

SCHEMA_SHA = "adc4d7708cf5df785bddd1a5120e9d3f04399289bbcf81b4ba117c2c60c2d2ac"
WIRE_SHA = "d8e0fe3d9442af5216c94c32013c0ee55dce7923b5716b1ef0adb1ca2f218ef6"
ARCH_SHA = "350f478c12158ec3ba876fb3b3e3d5fcf1d9b584c03522023e49b0354765fdca"
PHASE = "arguments"

class Stop(Exception):
    pass

def digest(data):
    return hashlib.sha256(data).hexdigest()

def verified(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise Stop("artifact_identity")
    return data

def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Stop("duplicate_json_key")
        result[key] = value
    return result

def validate(value, contract):
    kind = contract["type"]
    types = {"object": dict, "string": str, "integer": int, "boolean": bool}
    if type(value) is not types[kind]:
        raise Stop("reference_schema")
    if "const" in contract and value != contract["const"]:
        raise Stop("reference_schema")
    if kind == "object":
        if set(value) != set(contract["required"]):
            raise Stop("reference_schema")
        for key, child in contract["properties"].items():
            validate(value[key], child)
    if kind == "string":
        if len(value) < contract.get("minLength", 0):
            raise Stop("reference_schema")
        if "pattern" in contract and not re.fullmatch(contract["pattern"], value):
            raise Stop("reference_schema")

def normalized(path):
    return os.path.normcase(os.path.realpath(os.fspath(path)))

def within(path, parent):
    child, ancestor = normalized(path), normalized(parent)
    try:
        return os.path.commonpath([child, ancestor]) == ancestor
    except ValueError:
        # Different drives have no containment relation.
        if os.path.splitdrive(child)[0] != os.path.splitdrive(ancestor)[0]:
            return False
        raise Stop("output_containment")

def main():
    global PHASE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    PHASE = "locations"
    if os.name != "nt":
        raise Stop("target_windows_required")
    project = Path(args.project_root).resolve(strict=True)
    if not (project / "DECISIONS.md").is_file():
        raise Stop("project_root")
    if not (project / "protocol").is_dir():
        raise Stop("project_root")
    script = Path(__file__).resolve(strict=True)
    expected_script = project / "c1_capture_execution_environment_candidate_v1.py"
    if not expected_script.is_file() or not os.path.samefile(script, expected_script):
        raise Stop("capture_script_location")
    supplied_output = Path(args.output)
    if not supplied_output.is_absolute():
        raise Stop("absolute_output_required")
    parent = supplied_output.parent.resolve(strict=True)
    if not parent.is_dir():
        raise Stop("output_parent")
    output = parent / supplied_output.name
    if os.path.lexists(output):
        raise Stop("output_exists")
    if within(parent, project) or within(output, project):
        raise Stop("output_inside_repository")
    # Avoid ambiguous Windows final components and alternate data streams.
    name = output.name
    if (name != "c1_execution_environment_reference_candidate_v1.json"
            or ":" in name or name.endswith((".", " "))):
        raise Stop("output_name")
    PHASE = "contract_identities"
    schema_bytes = verified(
        project / "protocol/c1_execution_environment_reference_schema_v1.json",
        SCHEMA_SHA,
    )
    verified(project / "protocol/c1_analysis_external_artifact_contract_v6.md", WIRE_SHA)
    verified(project / "protocol/c1_analysis_architecture_v7.md", ARCH_SHA)
    contract = json.loads(schema_bytes.decode("utf-8"), object_pairs_hook=unique_object)
    own_hash = digest(script.read_bytes())
    PHASE = "runtime_capture"
    # Installed dependency only: -I excludes the project/script directory.
    import numpy as np
    reference = {
        "schema_version": 1,
        "status": "ENVIRONMENT_REFERENCE_CANDIDATE",
        "runtime": {
            "python_implementation": platform.python_implementation(),
            "python_version": sys.version,
            "numpy_version": np.__version__,
            "os_name": os.name,
            "platform_system": platform.system(),
            "platform_release": platform.release(),
            "platform_version": platform.version(),
            "platform_machine": platform.machine(),
            "pointer_bits": struct.calcsize("P") * 8,
        },
        "capture": {
            "isolated": bool(sys.flags.isolated),
            "dont_write_bytecode": bool(sys.dont_write_bytecode),
            "numpy_import_succeeded": True,
            "capture_script_sha256": own_hash,
            "schema_sha256": SCHEMA_SHA,
            "wire_contract_sha256": WIRE_SHA,
            "architecture_sha256": ARCH_SHA,
        },
    }
    validate(reference, contract)
    data = (json.dumps(reference, ensure_ascii=True, sort_keys=True,
                       indent=2, allow_nan=False) + "\n").encode("utf-8")
    PHASE = "exclusive_write"
    with output.open("xb") as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    PHASE = "readback"
    if output.read_bytes() != data:
        raise Stop("reference_readback")
    print("RESULT: ENVIRONMENT_CAPTURED_PENDING_REVIEW")
    print("SHA256:", digest(data))
    print("No environment freeze or campaign authorization established.")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Stop as exc:
        print("STOP:", str(exc))
        print("phase:", PHASE)
        raise SystemExit(2)
    except KeyboardInterrupt:
        print("STOP: interrupted")
        print("phase:", PHASE)
        raise SystemExit(2)
    except Exception as exc:
        print("ERROR:", type(exc).__name__)
        print("phase:", PHASE)
        raise SystemExit(3)
