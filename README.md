# Agent Config Check

[English · Quickstart](#quickstart) · [Deutsch · Kurzstart](#kurzstart)

Catch shared chat destinations, broken department assignments and unsafe
defaults before a team adopts a configuration. This read-only CLI checks one
local JSON file offline. It needs Python 3.9+ and the standard library.

## Quickstart

From this directory, run the passing example in one command.

```sh
python3 -I -B check.py examples/pass.json
```

Expect `OK` and exit 0. For a negative test, run
`python3 -I -B check.py examples/fail.json`. Expect exit 1 and these four lines
on standard error.

```text
UNSAFE_DEFAULT $.defaults.read_only
DUPLICATE_CHAT $.departments[1].chat
UNKNOWN_DEPARTMENT $.agents[0].department
MISSING $.agents[1].department
```

Use the passing example as a template. Save a working copy as `local.json`
and run `python3 -I -B check.py local.json`. Use a trusted local regular file.
Prefix filenames beginning with a dash with `./`. The Python flags isolate
imports and prevent bytecode cache writes.

## File format

All fields are required. Extra fields are rejected at every level.

| Top-level field | Required contents |
| --- | --- |
| `defaults` | Object with `read_only` and `require_approval`, both the JSON boolean `true`. |
| `departments` | Nonempty array of objects with a unique `id` and a unique `chat`. |
| `agents` | Nonempty array of objects with a unique `id` and a `department` matching a department ID. |

IDs are strings of 1–32 characters matching `[a-z][a-z0-9-]{0,31}`.
Each array has its own ID namespace. A chat is `#` followed by the same name
format. Comparisons are exact. Multiple agents can share a department.

## Results

| Exit | Meaning | Output |
| --- | --- | --- |
| 0 | All checks passed | `OK` on stdout |
| 1 | Invalid input or a finding | `INVALID_JSON`, `TOO_LARGE` or validation codes on stderr |
| 2 | Wrong arguments or file unavailable | Fixed usage line or `FILE_ERROR` on stderr |

Locations use fixed schema names and zero-based array indexes. For example,
`departments[1]` means the second department. An unknown field is reported
at its containing object. The CLI omits file paths, supplied keys, values and
exception text. After 20 findings, `MORE_ERRORS` indicates additional errors.
Fix the reported issues and rerun. Run all tests with
`python3 -I -B test_check.py`.

## Scope and limits

- Use UTF-8 JSON without a byte order mark, up to 1 MiB and 32 levels below
  the root. Duplicate object keys, unpaired surrogates, nonstandard numeric
  constants and malformed JSON are rejected. No schema field accepts numbers.
- `POSSIBLE_SECRET $` flags the whole document for private review. Checks
  include sensitive field names, bearer strings, credential assignments,
  private key headers, runs of 24 hexadecimal characters and long token-like
  strings. Ordinary names can match. Short, encoded or unfamiliar secrets
  can pass undetected. Keep credentials out of configuration files.

  For example, the synthetic department ID `token-counter` fits the ID
  format, but the heuristic reads `token-` followed by text as a possible
  credential assignment. With `token-counter` in `departments[0].id` and the
  matching `agents[].department` references, the only finding is
  `POSSIBLE_SECRET $` (exit 1). Rename the ID and every matching reference
  to `usage-counter` to get `OK` (exit 0) in an otherwise valid file.
  Remove genuine secrets from the file. Never disguise them to pass the check.
- Checks cover the declared structure only. The tool cannot verify live
  permissions, chat aliases or actual runtime behavior. It never applies a
  configuration, executes its contents or contacts a service. Shell history
  and process listings may expose file names independently of CLI output.

## Kurzstart

Im Projektordner mit Python 3.9 oder neuer offline prüfen.

```sh
python3 -I -B check.py examples/pass.json
```

Bei Erfolg erscheint `OK` (Rückgabewert 0). Mit `examples/fail.json`
erscheinen vier Meldungen (1). Bei falschem Aufruf oder nicht lesbarer Datei
ist der Rückgabewert 2. Die Prüfung ändert keine Einstellungen und kann
Geheimnisse übersehen.

Die synthetische Abteilungs-ID `token-counter` entspricht dem ID-Format.
Die Heuristik wertet aber `token-` mit nachfolgendem Text als mögliche
Angabe von Zugangsdaten. Steht `token-counter` in `departments[0].id` und in
den zugehörigen Verweisen unter `agents[].department`, erscheint
in einer ansonsten gültigen Datei nur `POSSIBLE_SECRET $` (Rückgabewert 1).
Benenne die ID und alle zugehörigen Verweise in `usage-counter` um.
Danach erscheint `OK` (Rückgabewert 0). Entferne echte Geheimnisse aus der
Datei. Verschleiere sie niemals, um die Prüfung zu bestehen.

## License

MIT. See [LICENSE](LICENSE).
