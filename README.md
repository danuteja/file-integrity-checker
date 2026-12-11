# file-integrity-checker

A small local tool that records SHA-256 hashes for every file in a folder and
later tells you exactly what changed: files modified, files added, files
removed.

This is the simplest useful version of the question a forensic examiner asks
about evidence: "is this the same file I looked at before?" Standard library
only, no network access, no writes outside the baseline file.

## Why it exists

Hashing is easy to call and easy to get subtly wrong: reading a whole file
into memory, forgetting the file name in the output, or hashing the baseline
into itself so the second run always looks changed. This tool is a small,
readable answer to those problems.

## Quick start

```bash
# 1. Record the current state of a folder
python3 integrity.py baseline sample_data -o baseline.json

# 2. Check it later
python3 integrity.py verify sample_data -f baseline.json
```

Exit codes: `0` everything matches, `1` something changed, `2` bad input
(missing folder, wrong baseline file).

## Example output

Real runs on the bundled `sample_data/` folder.

Recording the baseline:

```text
$ python3 integrity.py baseline sample_data -o baseline.json
Baseline written to baseline.json with 3 file(s).
```

Checking an untouched folder:

```text
$ python3 integrity.py verify sample_data -f baseline.json
Baseline: baseline.json (3 files, created 2026-12-11T13:40:00Z)
Unchanged: 3
Modified:  0
Missing:   0
Added:     0

RESULT: OK - every file matches the baseline
```

After editing two files and deleting one:

```text
$ python3 integrity.py verify sample_data -f baseline.json
Baseline: baseline.json (3 files, created 2026-12-11T13:40:00Z)
Unchanged: 0
Modified:  2
  items.csv
  notes.txt
Missing:   1
  config.ini
Added:     0

RESULT: CHANGED - the folder no longer matches the baseline
```

The command exits `1` in that case, so it can gate a backup or a release step.

## What the baseline file looks like

```json
{
  "version": 1,
  "created_at": "2026-12-11T13:40:00Z",
  "root": "sample_data",
  "file_count": 3,
  "files": {
    "config.ini": { "sha256": "…", "size": 63 },
    "items.csv": { "sha256": "…", "size": 57 },
    "notes.txt": { "sha256": "…", "size": 148 }
  }
}
```

Paths are stored relative to the folder and sorted, so the same folder always
produces the same baseline on any machine.

## Options

| Flag | Applies to | Meaning |
| --- | --- | --- |
| `-o, --output` | `baseline` | where to write the baseline (default `baseline.json`) |
| `-f, --file` | `verify` | baseline to check against (default `baseline.json`) |
| `--exclude` | both | glob to skip, repeatable (default `__pycache__/*`, `*.pyc`, `.git/*`) |

The baseline file never hashes itself, so a second run does not report a false
change.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

10 tests cover hashing, a clean verify, an edited file, a same-size edit,
added and missing files, excluding patterns, the baseline-not-hashing-itself
case and the CLI exit codes.

## Limits

- It detects that a file changed, not who changed it or when. For that you
  need filesystem auditing or a custody log.
- A baseline is only as trustworthy as the copy you keep. Keep it somewhere
  the person you are checking against cannot edit.
- No signing or timestamping of the baseline file. Anyone who can rewrite both
  the files and the baseline can make them agree.
- Large trees are hashed single-threaded; fine for a few thousand files, slow
  for a whole disk.

## AI assistance

The initial version of this code, its tests, the sample data and this README
were written with help from an AI assistant (Instinct). The tests pass when
run with the command above, but the author has not independently built,
reviewed or audited the code line by line. Treat it as a learning project,
not production software.
