"""Compare two explicit form manifests without running or deploying an app."""
import argparse
import json
import re
import sys
from pathlib import Path

MAX_BYTES = 128 * 1024
MAX_FIELDS = 200
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,63}")
TYPES = {"text": str, "integer": int, "boolean": bool}


class ContractError(ValueError):
    """Input could not safely be interpreted as a form contract."""


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ContractError("duplicate JSON object key")
        result[key] = value
    return result


def reject_constant(_token):
    raise ContractError("non-finite numbers are not supported")


def read_manifest(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ContractError("manifest exceeds the size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object,
                      parse_constant=reject_constant)


def identifier(item):
    return isinstance(item, str) and IDENTIFIER.fullmatch(item) is not None


def index_fields(manifest):
    if not isinstance(manifest, dict) or set(manifest) != {"form_id", "fields"}:
        raise ContractError("manifest must contain form_id and fields")
    form_id, fields = manifest["form_id"], manifest["fields"]
    if not identifier(form_id) or not isinstance(fields, list) or len(fields) > MAX_FIELDS:
        raise ContractError("invalid form_id or field list")
    by_id, names = {}, set()
    keys = {"id", "name", "type", "required"}
    for item in fields:
        if not isinstance(item, dict) or set(item) not in (keys, keys | {"default"}):
            raise ContractError("a field must have id, name, type, required and optionally default")
        field_id, name, kind = item["id"], item["name"], item["type"]
        if not identifier(field_id) or not identifier(name):
            raise ContractError("field IDs and names must be lowercase identifiers")
        if field_id in by_id or name in names:
            raise ContractError("duplicate field ID or submission name")
        if not isinstance(kind, str) or kind not in TYPES or type(item["required"]) is not bool:
            raise ContractError("invalid field type or required flag")
        if "default" in item:
            default = item["default"]
            if type(default) is not TYPES[kind]:
                raise ContractError("default must match the declared field type")
            if kind == "text":
                if len(default) > 500:
                    raise ContractError("text default exceeds 500 characters")
                default.encode("utf-8")
        by_id[field_id] = item
        names.add(name)
    return form_id, by_id


def compare(preview, publish):
    """Return a deterministic, conservatively classified report."""
    expected_form, expected = index_fields(preview)
    candidate_form, candidate = index_fields(publish)
    if expected_form != candidate_form:
        raise ContractError("the manifests refer to different forms")
    findings = []

    def add(level, code, field_id, message):
        findings.append({"level": level, "code": code, "field_id": field_id, "message": message})

    for field_id in sorted(expected.keys() | candidate.keys()):
        old, new = expected.get(field_id), candidate.get(field_id)
        if old is None:
            if new["required"]:
                add("block", "added_required_field", field_id,
                    "A new required field changes the approved submission contract.")
            else:
                add("review", "added_optional_field", field_id,
                    "Review the additional optional field before publishing.")
            continue
        if new is None:
            add("block", "missing_field", field_id, "An approved field is absent.")
            continue
        if old["name"] != new["name"]:
            add("block", "renamed_field", field_id,
                "The stable field ID now submits under a different name.")
        if old["type"] != new["type"]:
            add("block", "changed_type", field_id, "The accepted field type changed.")
        if old["required"] != new["required"]:
            add("block", "changed_required", field_id, "The required flag changed.")
        if ("default" in old) != ("default" in new) or (
                "default" in old and "default" in new
                and (type(old["default"]) is not type(new["default"])
                     or old["default"] != new["default"])):
            add("block", "changed_default", field_id,
                "The default was changed, added, or removed.")
    blocked = sum(f["level"] == "block" for f in findings)
    review = len(findings) - blocked
    return {"form_id": expected_form,
            "status": "BLOCK" if blocked else "REVIEW" if review else "READY",
            "blockers": blocked, "review_items": review, "findings": findings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("preview", type=Path, help="approved preview manifest")
    parser.add_argument("publish", type=Path, help="selected publish manifest")
    args = parser.parse_args(argv)
    try:
        report = compare(read_manifest(args.preview), read_manifest(args.publish))
    except UnicodeError:
        print("Invalid input: manifests and text defaults must be valid UTF-8.", file=sys.stderr)
        return 2
    except ContractError as exc:
        print(f"Invalid input: {exc}.", file=sys.stderr)
        return 2
    except (OSError, ValueError, RecursionError):
        print("Invalid input: cannot read or parse a manifest.", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2))
    return {"READY": 0, "BLOCK": 1, "REVIEW": 3}[report["status"]]


if __name__ == "__main__":
    sys.exit(main())
