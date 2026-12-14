# Hints: keep a secret in your keychain, not in the KB

A key, token, password, or passcode never goes in a note or in `raw/`. Store it in your operating system's keychain. In the KB, write only its name and where it lives.

## Store it

Each command prompts for the value, so it never shows in your shell history or in the agent's output.

| OS | Command |
|---|---|
| macOS | `security add-generic-password -s <name> -a "$USER" -w` |
| Linux | `secret-tool store --label=<name> service <name>` (install with `sudo apt-get install libsecret-tools`) |

Use a clear name, for example `payments-db-readonly`. On macOS, add `-U` to replace a value that exists.

## Read it back

| OS | Command |
|---|---|
| macOS | `security find-generic-password -s <name> -w` |
| Linux | `secret-tool lookup service <name>` |

## Point to it from the KB

In a source or connector card, name the secret and its location, never the value:

```markdown
Credentials: keychain item `payments-db-readonly` (macOS: security, Linux: secret-tool). Ask the platform team for access.
```

## Remove it from the original

If the secret is in a file you want to add, delete it from that file first, or replace it with `[REDACTED]`. Then run `keel ingest` or `keel import` again. If the secret was shared or committed anywhere, rotate it.

Windows is not supported yet.
