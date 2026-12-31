"""Compare two normalized conversation snapshots without echoing titles or message bodies."""
import argparse
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys

EXAMPLES = Path(__file__).resolve().parent / "examples"
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}")
MESSAGE_FIELDS = ("parent_id", "role", "text")


class InvalidSnapshot(ValueError):
    pass


@dataclass
class Conversation:
    title: str
    messages: dict


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidSnapshot("repeated JSON object key")
        result[key] = value
    return result


def require_fields(value, expected, location):
    if not isinstance(value, dict) or value.keys() != set(expected):
        raise InvalidSnapshot(f"{location} must contain exactly {', '.join(expected)}")


def keyed(rows, expected, location):
    if not isinstance(rows, list):
        raise InvalidSnapshot(f"{location} must be an array")
    result = {}
    for index, row in enumerate(rows):
        where = f"{location}[{index}]"
        require_fields(row, expected, where)
        key = row["id"]
        if not isinstance(key, str) or not ID.fullmatch(key):
            raise InvalidSnapshot(f"{where} has an invalid ID")
        if key in result:
            raise InvalidSnapshot(f"{where} repeats an ID in this array")
        result[key] = row
    return result


def load_snapshot(path):
    doc = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    require_fields(doc, ("conversations",), "snapshot")
    conversations = keyed(doc["conversations"], ("id", "title", "messages"), "conversations")
    result = {}
    for cid, row in conversations.items():
        if not isinstance(row["title"], str):
            raise InvalidSnapshot(f"{cid} needs a string title")
        messages = keyed(row["messages"], ("id", *MESSAGE_FIELDS), f"{cid}.messages")
        for mid, msg in messages.items():
            if not isinstance(msg["role"], str) or not isinstance(msg["text"], str):
                raise InvalidSnapshot(f"{cid}/{mid} needs a string role and text")
            parent = msg["parent_id"]
            if parent is not None and (not isinstance(parent, str) or not ID.fullmatch(parent)):
                raise InvalidSnapshot(f"{cid}/{mid} needs a valid parent ID or null")
        result[cid] = Conversation(row["title"], messages)
    return result


def counts(snapshot):
    return {"conversations": len(snapshot),
            "messages": sum(len(c.messages) for c in snapshot.values())}


def compare(earlier, later):
    records = []
    for cid in sorted(earlier.keys() | later.keys()):
        if cid not in earlier or cid not in later:
            status = "added" if cid in later else "absent"
            records.append({"conversation": cid, "status": status})
            continue
        old, new = earlier[cid], later[cid]
        added = sorted(new.messages.keys() - old.messages.keys())
        absent = sorted(old.messages.keys() - new.messages.keys())
        edited = {}
        for mid in sorted(old.messages.keys() & new.messages.keys()):
            fields = [f for f in MESSAGE_FIELDS if old.messages[mid][f] != new.messages[mid][f]]
            if fields:
                edited[mid] = fields
        metadata = ["title"] if old.title != new.title else []
        records.append({
            "conversation": cid, "status": "changed" if metadata or added or absent or edited else "unchanged",
            "metadata": metadata, "messages_added": added, "messages_absent": absent, "messages_edited": edited,
        })
    return {"earlier": counts(earlier), "later": counts(later), "conversations": records}


def format_report(report):
    lines = ["Conversation archive diff", ""]
    for label in ("earlier", "later"):
        n = report[label]
        lines.append(f"{label.capitalize():7}  {n['conversations']} conversations, {n['messages']} messages")
    for record in report["conversations"]:
        lines.extend(("", f"{record['status'].upper():9}  {record['conversation']}"))
        if record["status"] == "changed":
            if record["metadata"]:
                lines.append("           conversation fields changed: " + ", ".join(record["metadata"]))
            for mid, fields in record["messages_edited"].items():
                lines.append(f"           edited message {mid} ({', '.join(fields)})")
            for mid in record["messages_added"]:
                lines.append(f"           added message {mid}")
            for mid in record["messages_absent"]:
                lines.append(f"           absent message {mid}")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshots", type=Path, nargs="*", metavar="FILE",
                        help="Earlier and later JSON files (default: the two bundled examples)")
    parser.add_argument("--json", action="store_true", help="Print a machine-readable report")
    parser.add_argument("--check", action="store_true", help="Exit with status 1 when differences are found")
    args = parser.parse_args(argv)
    if len(args.snapshots) not in (0, 2):
        parser.error("provide both earlier and later snapshots, or omit both")
    paths = args.snapshots or [EXAMPLES / "earlier.json", EXAMPLES / "later.json"]
    snapshots = []
    for label, path in zip(("earlier", "later"), paths):
        try:
            snapshots.append(load_snapshot(path))
        except (OSError, UnicodeError, ValueError, RecursionError) as exc:
            detail = str(exc) if isinstance(exc, InvalidSnapshot) else "unreadable or invalid UTF-8 JSON"
            parser.exit(2, f"{label} snapshot: {detail}\n")
    report = compare(*snapshots)
    print(json.dumps(report, indent=2) if args.json else format_report(report))
    changed = any(r["status"] != "unchanged" for r in report["conversations"])
    return int(args.check and changed)


if __name__ == "__main__":
    sys.exit(main())
