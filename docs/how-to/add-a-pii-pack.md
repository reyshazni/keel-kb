# How to add a PII pack

```mermaid
flowchart LR
  J[pii/name.json] --> Y[keel.yaml pii_packs]
  Y --> L[bin/keel lint]
  Y --> I[bin/keel ingest and capture]
```

The example adds a pack for UK National Insurance numbers.

1. Make `pii/uk.json`:
   ```json
   {
     "errors": [["UK National Insurance number", "\\b[A-CEGHJ-PR-TW-Z]{2}\\d{6}[A-D]\\b"]],
     "warnings": []
   }
   ```
2. Add the pack to `keel.yaml`: `pii_packs: [default, uk]`.
3. Test the pattern:
   ```sh
   python3 -m unittest discover -s tests
   bin/keel lint
   ```
   The unit test `test_every_pack_compiles` fails if a regex does not compile.
4. If lint now reports false positives in real docs, make the regex stricter. Do not move the pattern to `warnings` to silence it.

An `errors` match blocks `ingest` and `capture`, and fails `lint`. A `warnings` match prints a warning only. Regex finds common formats. It does not find every piece of personal data, so reviewers still read every diff.
