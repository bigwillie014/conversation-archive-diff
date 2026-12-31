# Conversation Archive Diff

Two exports each contain three conversations and six messages. Did anything change? This offline Python CLI finds a text edit and a replaced message ID, while recognizing that a third conversation merely changed row order.

## Run the demo

From the repository root, run the following command with Python 3.9 or later. The two fictional snapshots are included.

```sh
python3 archive_diff.py
```

```text
Conversation archive diff

Earlier  3 conversations, 6 messages
Later    3 conversations, 6 messages

CHANGED    map-desk
           edited message reply (text)

UNCHANGED  print-room

CHANGED    seed-library
           added message second-note
           absent message first-note
```

In **map-desk**, the same reply changes “east” to “west.” In **seed-library**, the text stays identical but the ID changes. The report records one ID added and one absent. In **print-room**, the reply appears before its parent in the later file, but both records and their relationship are intact. [Earlier snapshot](examples/earlier.json) · [Later snapshot](examples/later.json)

## Compare another pair

```sh
python3 archive_diff.py earlier.json later.json --json
python3 archive_diff.py earlier.json later.json --check
```

Each UTF-8 JSON file uses the small normalized schema shown in the examples. The top-level `conversations` array contains objects with `id`, `title`, and `messages`. Each message contains `id`, `parent_id` (a string ID or null), `role`, and `text`. Convert provider-native exports to this schema before comparing them.

The tool matches conversations by ID and messages by ID within their conversation. It compares strings exactly, including whitespace, and ignores array order. A changed parent link is reported separately from a text edit. An absent ID means the later input lacks it. These snapshots alone cannot establish when or why a record disappeared.

Reports include IDs and the names of fields that changed. Message bodies and titles stay out of both report formats. Use shareable IDs if you intend to publish a report. The CLI reads the two input files and writes its report to standard output.

| Exit status | Meaning |
| --- | --- |
| 0 | Comparison completed. With `--check`, the snapshots match. |
| 1 | `--check` found differences. |
| 2 | Invalid input or command usage. Duplicate IDs, duplicate JSON keys and unsupported fields fail validation. |

## Verify

```sh
python3 -m unittest discover -s tests -v
```

The tests call the CLI from outside the repository directory. They check the bundled cases, shuffled inputs, reused IDs across conversations, parent and role changes, report privacy, unchanged source files, and exit codes. [Regression tests](tests/test_archive_diff.py)
