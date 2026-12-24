"""Merge keel's settings into a user's JSON file, and take back only what keel added."""

import copy
from typing import Any

from keel.errors import KeelError

Entry = dict[str, Any]

# The user's value wins for these when the file already sets them.
_USER_WINS = frozenset({"viewMode", "outputStyle"})


def _mismatch(name: str, at: list[str]) -> KeelError:
    return KeelError(f"{name}: keel and the file hold different kinds of value at {'.'.join(at)}")


def merge_settings(
    user: dict[str, Any] | None,
    template: dict[str, Any],
    owned: list[Entry],
    name: str,
) -> tuple[dict[str, Any], list[Entry]]:
    """Return the user's settings with the template added, and the entries keel now owns.

    A list element or scalar that keel adds is owned. One the user already had is not,
    unless an earlier merge owned it. Entries in owned that the template dropped are removed.
    """
    if user is not None and not isinstance(user, dict):
        raise _mismatch(name, ["(top level)"])
    stale = [e for e in owned if not _in_template(template, e)]
    merger = _Merger(owned, name)
    tree = unmerge_settings(user or {}, stale)
    merger.merge(tree, template, [])
    return tree, merger.added


def _in_template(template: dict[str, Any], entry: Entry) -> bool:
    node: Any = template
    for key in entry["at"]:
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return entry["value"] in node if isinstance(node, list) else node == entry["value"]


class _Merger:
    """One merge run: the entries owned before it, the ones it adds or keeps, the file name."""

    def __init__(self, owned: list[Entry], name: str) -> None:
        self.owned, self.name = owned, name
        self.added: list[Entry] = []

    def merge(self, user: dict[str, Any], template: dict[str, Any], at: list[str]) -> None:
        for key, want in template.items():
            here = [*at, key]
            if isinstance(want, dict):
                self.merge(self._container(user, key, {}, here), want, here)
            elif isinstance(want, list):
                self._list(self._container(user, key, [], here), want, here)
            else:
                self._scalar(user, key, want, here)

    def _container(
        self, user: dict[str, Any], key: str, empty: dict[str, Any] | list[Any], at: list[str]
    ) -> Any:  # noqa: ANN401
        if type(user.setdefault(key, empty)) is not type(empty):
            raise _mismatch(self.name, at)
        return user[key]

    def _list(self, have: list[Any], want: list[Any], at: list[str]) -> None:
        for item in want:
            entry = {"at": at, "value": copy.deepcopy(item)}
            if item not in have:
                have.append(copy.deepcopy(item))
                self.added.append(entry)
            elif entry in self.owned:
                self.added.append(entry)

    def _scalar(self, user: dict[str, Any], key: str, want: object, at: list[str]) -> None:
        entry = {"at": at, "value": want}
        if key in user and isinstance(user[key], dict | list):
            raise _mismatch(self.name, at)
        if key in user and user[key] == want:
            if entry in self.owned:
                self.added.append(entry)
        elif key not in user or key not in _USER_WINS:
            user[key] = want
            self.added.append(entry)


def unmerge_settings(user: dict[str, Any], owned: list[Entry]) -> dict[str, Any]:
    """Return the settings without the owned entries that are still there.

    A list or dict that this empties is removed too.
    """
    tree = copy.deepcopy(user)
    for entry in owned:
        trail = _trail(tree, entry["at"])
        if trail is None:
            continue
        node = trail[-1]
        if isinstance(node, list):
            if entry["value"] not in node:
                continue
            node.remove(entry["value"])
        elif len(trail) > 1 and isinstance(trail[-2], dict):
            if node != entry["value"]:
                continue
            del trail[-2][entry["at"][-1]]
        else:
            continue
        _prune(tree, entry["at"])
    return tree


def _trail(tree: dict[str, Any], at: list[str]) -> list[Any] | None:
    """Return the nodes from the root down to at, or None when the path is gone."""
    trail: list[Any] = [tree]
    for key in at:
        node = trail[-1]
        if not isinstance(node, dict) or key not in node:
            return None
        trail.append(node[key])
    return trail


def _prune(tree: dict[str, Any], at: list[str]) -> None:
    """Remove the empty lists and dicts along at, deepest first."""
    for depth in range(len(at), 0, -1):
        trail = _trail(tree, at[:depth])
        if trail is None or trail[-1] or not isinstance(trail[-1], dict | list):
            return
        del trail[-2][at[depth - 1]]


def adopt(user: dict[str, Any], templates: list[dict[str, Any]]) -> tuple[list[Entry], bool]:
    """Return the entries of a file that match a template, and whether it holds anything else.

    Used once, on a file an older keel wrote whole. An entry that no template holds is the user's.
    """
    owned: list[Entry] = []
    extra = False
    for entry in _entries(user, []):
        if any(_in_template(t, entry) for t in templates):
            owned.append(entry)
        else:
            extra = True
    return owned, extra


def _entries(node: dict[str, Any], at: list[str]) -> list[Entry]:
    """Return the list elements and scalars under node, in file order. An empty one counts too."""
    found: list[Entry] = []
    for key, value in node.items():
        here = [*at, key]
        if isinstance(value, dict) and value:
            found += _entries(value, here)
        elif isinstance(value, list) and value:
            found += [{"at": here, "value": item} for item in value]
        else:
            found.append({"at": here, "value": value})
    return found
