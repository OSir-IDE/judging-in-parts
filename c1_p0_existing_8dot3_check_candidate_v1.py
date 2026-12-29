"""Candidate complementary 8.3 check; review/commit before operator execution.

No P0 generation, source enumeration or locked-source argument. Existing
candidate directories are inspected only through pathname metadata.
"""
import sys
if not sys.flags.isolated:
    sys.stdout.write("STOP: isolated_python_required\n")
    raise SystemExit(2)
sys.dont_write_bytecode = True

import argparse
import ctypes
import hashlib
import json
import os
import platform
import types
from pathlib import Path

TOOL_NAME = "c1_p0_materialize_test_inputs_v1.py"
TOOL_SHA = "5d71ed8005c2e43900a0f6cc642af4cfad60a0af4e3ee4cfd647ebfbe7a1cf85"
BASELINE_SHA = "751f600bb3d731e9b9b0204135dccf71270071c06aacd70a5e2fe013f9a9eeb1"
ATTR_SHA = "459da880b2b9f93f8777b7be3453d807609e6bdc5fd2ac8dc0e4affbe7d7107e"
SLOTS = [("program_files", "ProgramFiles"),
         ("program_files_x86", "ProgramFiles(x86)"),
         ("user_profile", "USERPROFILE"), ("temp", "TEMP"),
         ("local_appdata", "LOCALAPPDATA"), ("project_root", None)]


class Stop(Exception):
    pass


class SafeParser(argparse.ArgumentParser):
    def error(self, message):
        raise Stop("arguments_invalid")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, indent=2,
                       allow_nan=False) + "\n").encode("utf-8")


def load_verified_tool(root):
    path = root / TOOL_NAME
    source = path.read_bytes()
    if digest(source) != TOOL_SHA:
        raise Stop("tool_hash_mismatch")
    module = types.ModuleType("c1_p0_verified_alias_functions")
    module.__file__ = str(path)
    # Execute only the exact verified snapshot; __main__ CLI guard is false.
    exec(compile(source, str(path), "exec"), module.__dict__)
    for name in ("canonical", "same_path", "within"):
        if not callable(getattr(module, name, None)):
            raise Stop("tool_function_contract")
    return module


def path_function(api_name):
    library = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = getattr(library, api_name)
    fn.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint]
    fn.restype = ctypes.c_uint
    return fn


def api_path(fn, path, kind):
    needed = fn(str(path), None, 0)
    if not needed:
        raise Stop(kind + "_path_api_failed")
    if needed > 32768:
        raise Stop(kind + "_path_buffer_limit")
    buffer = ctypes.create_unicode_buffer(needed)
    actual = fn(str(path), buffer, needed)
    if not actual or actual >= needed:
        raise Stop(kind + "_path_api_failed")
    return Path(buffer.value)


def checks(module, short, long):
    return {
        "same_path": bool(module.same_path(short, long)),
        "canonical_equal": module.canonical(short) == module.canonical(long),
        "short_child_within_long": bool(module.within(short / "new_output", long)),
        "long_child_within_short": bool(module.within(long / "new_output", short)),
        "negative_sibling_outside": not module.within(short / "x", long / "altro"),
    }


def verify(args):
    if os.name != "nt":
        raise Stop("target_windows_required")
    root = args.project_root.resolve(strict=True)
    if not (root / "DECISIONS.md").is_file() or not (root / "protocol").is_dir():
        raise Stop("project_root_contract")
    module = load_verified_tool(root)
    baseline_bytes = args.baseline_report.read_bytes()
    if digest(baseline_bytes) != BASELINE_SHA:
        raise Stop("baseline_report_hash_mismatch")
    baseline = json.loads(baseline_bytes)
    if (baseline["tool_sha256"] != TOOL_SHA or baseline["os_name"] != "nt"
            or baseline["python_version"] != sys.version
            or baseline["platform"] != platform.platform()):
        raise Stop("baseline_runtime_or_tool_mismatch")
    attrs = (root / ".gitattributes").read_bytes()
    if digest(attrs) != ATTR_SHA:
        raise Stop("gitattributes_hash_mismatch")
    report = args.report.resolve()
    if not report.parent.is_dir() or report.exists():
        raise Stop("report_destination")
    if module.within(report, root) or module.same_path(report, args.baseline_report):
        raise Stop("report_inside_project_or_baseline")

    long_fn = path_function("GetLongPathNameW")
    short_fn = path_function("GetShortPathNameW")
    results = []
    alias_count = 0
    for slot, variable in SLOTS:
        value = str(root) if variable is None else os.environ.get(variable)
        if not value:
            results.append({"slot": slot, "state": "UNAVAILABLE_ENVIRONMENT",
                            "environment_value_was_short_form": None})
            continue
        supplied = Path(os.path.abspath(value))
        if not supplied.is_dir():
            results.append({"slot": slot, "state": "UNAVAILABLE_DIRECTORY",
                            "environment_value_was_short_form": None})
            continue
        long = api_path(long_fn, supplied, "long")
        environment_was_short = (
            os.path.normcase(os.path.normpath(str(supplied)))
            != os.path.normcase(os.path.normpath(str(long))))
        short = api_path(short_fn, long, "short")
        # Exclude differences consisting only of letter case/separators.
        distinct = os.path.normcase(os.path.normpath(str(short))) != os.path.normcase(os.path.normpath(str(long)))
        if not distinct:
            results.append({"slot": slot, "state": "NO_DISTINCT_SHORT_FORM",
                            "environment_value_was_short_form": environment_was_short})
            continue
        alias_count += 1
        primary = checks(module, short, long)
        case_variant = checks(module, Path(str(short).swapcase()), long)
        results.append({"slot": slot, "state": "ALIAS_FOUND",
                        "environment_value_was_short_form": environment_was_short,
                        "checks": primary, "swapcase_checks": case_variant,
                        "passed": all(primary.values()) and all(case_variant.values())})

    failed = any(item.get("passed") is False for item in results)
    status = "FAILED" if failed else ("ALIAS_CASE_VERIFIED" if alias_count else "NO_ALIAS_AVAILABLE")
    payload = {
        "report_type": "c1_p0_existing_8dot3_complementary_validation",
        "report_version": 1, "status": status,
        "script_sha256": digest(Path(__file__).read_bytes()),
        "tool_sha256": TOOL_SHA, "baseline_report_sha256": BASELINE_SHA,
        "gitattributes_sha256": ATTR_SHA,
        "python_version": sys.version, "python_isolated": bool(sys.flags.isolated),
        "platform": platform.platform(), "os_name": os.name,
        "candidate_slots": len(SLOTS), "alias_pairs_tested": alias_count,
        "results": results, "coverage": "verified tool pathname functions only",
        "end_to_end_short_name_materialization_tested": False,
        "candidate_directories_enumerated": False, "real_sources_accessed": False,
        "content_reads": ["verified_tool", "baseline_report", "gitattributes", "script_self"],
        "volume_configuration_changed": False, "campaign_authorized": False,
    }
    data = encoded(payload)
    with report.open("xb") as handle:
        if handle.write(data) != len(data):
            raise Stop("report_short_write")
        handle.flush()
        os.fsync(handle.fileno())
    if report.read_bytes() != data:
        raise Stop("report_readback_mismatch")
    return status, digest(data), alias_count


def main(argv=None):
    try:
        parser = SafeParser(add_help=False, allow_abbrev=False)
        parser.add_argument("--project-root", type=Path, required=True)
        parser.add_argument("--baseline-report", type=Path, required=True)
        parser.add_argument("--report", type=Path, required=True)
        status, sha, count = verify(parser.parse_args(argv))
    except Stop as exc:
        print("STOP: " + str(exc))
        return 2
    except KeyboardInterrupt:
        print("STOP: interrupted")
        return 130
    except Exception as exc:
        print("STOP: " + type(exc).__name__)
        return 3
    except BaseException:
        print("STOP: controlled_base_exception")
        return 2
    print("RESULT: " + status)
    print("alias_pairs_tested: " + str(count))
    print("Report SHA256: " + sha)
    return {"ALIAS_CASE_VERIFIED": 0, "FAILED": 1, "NO_ALIAS_AVAILABLE": 4}[status]


if __name__ == "__main__":
    raise SystemExit(main())
