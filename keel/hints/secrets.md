# Hints: keep a secret in your keychain, not in the KB

A key, token, password, or passcode never goes in a note or in `raw/`. Store it in your operating system's keychain. In the KB, write only its name and where it lives.

## Name it

The keychain tells items apart by service and account only. A clear namespace keeps keel's items apart from every other app's.

| Field | What to put | Example |
|---|---|---|
| service | `keel.<kb>.<system>` | `keel.payments-team.payments-db` |
| account | The login at that system: a database role, an API key id, or an email. Not your computer's user name | `readonly` |
| label | A readable name for the keychain app | `keel payments-team: payments-db (readonly)` |

## Store it

Each command prompts for the value, so it never shows in your shell history or in the agent's output.

macOS:

```sh
security add-generic-password -s keel.payments-team.payments-db -a readonly -l "keel payments-team: payments-db (readonly)" -w
```

Add `-U` to replace a value that exists.

Linux (install with `sudo apt-get install libsecret-tools`):

```sh
secret-tool store --label="keel payments-team: payments-db (readonly)" service keel.payments-team.payments-db username readonly kb payments-team
```

The `service` and `username` attributes are the ones Python's `keyring` uses, so other tools can read the item too.

## Read it back

| OS | Command |
|---|---|
| macOS | `security find-generic-password -s keel.payments-team.payments-db -a readonly -w` |
| Linux | `secret-tool lookup service keel.payments-team.payments-db username readonly` |
| Both, with `keyring` installed | `keyring get keel.payments-team.payments-db readonly` |

To list a KB's secrets on Linux: `secret-tool search --all kb payments-team`. On macOS, open Keychain Access and search for `keel.payments-team`.

## Point to it from the KB

In a source or connector card, name the item, never the value:

```markdown
Credentials: keychain service `keel.payments-team.payments-db`, account `readonly`. Ask the platform team for access.
```

## Remove it from the original

If the secret is in a file you want to add, delete it from that file first, or replace it with `[REDACTED]`. Then run `keel ingest` or `keel import` again. If the secret was shared or committed anywhere, rotate it.

Windows is not supported yet.
