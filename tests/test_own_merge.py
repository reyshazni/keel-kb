"""Checks that the settings merge keeps the user's entries and removes only keel's."""

import copy
import json
import unittest
from typing import Any, cast

from keel.errors import KeelError
from keel.own.merge import Entry, merge_settings, unmerge_settings

HOOK = {"matcher": "Bash", "hooks": [{"type": "command", "command": "keel hook pre-tool"}]}
USER_HOOK = {"matcher": "Edit", "hooks": [{"type": "command", "command": "mine"}]}
TEMPLATE: dict[str, Any] = {
    "viewMode": "focus",
    "permissions": {
        "allow": ["Bash(git status:*)", "Bash(keel search:*)"],
        "deny": ["Edit(/raw/**)", "Read(.env)"],
    },
    "hooks": {"PreToolUse": [HOOK]},
}


def merge(
    user: object, template: dict[str, Any] = TEMPLATE, owned: list[Entry] | None = None
) -> tuple[dict[str, Any], list[Entry]]:
    return merge_settings(
        cast("dict[str, Any] | None", user), copy.deepcopy(template), owned or [], "settings.json"
    )


class MergeSettingsTest(unittest.TestCase):
    def test_happy_path_keeps_user_entries_and_owns_only_additions(self) -> None:
        user: dict[str, Any] = {
            "env": {"A": "1"},
            "permissions": {"allow": ["Bash(ls:*)"]},
            "hooks": {"PreToolUse": [USER_HOOK]},
        }
        out, owned = merge(user)
        self.assertEqual(out["env"], {"A": "1"})
        self.assertEqual(
            out["permissions"]["allow"],
            ["Bash(ls:*)", "Bash(git status:*)", "Bash(keel search:*)"],
        )
        self.assertEqual(out["permissions"]["deny"], ["Edit(/raw/**)", "Read(.env)"])
        self.assertEqual(out["hooks"]["PreToolUse"], [USER_HOOK, HOOK])
        self.assertEqual(list(out), ["env", "permissions", "hooks", "viewMode"])
        self.assertNotIn({"at": ["permissions", "allow"], "value": "Bash(ls:*)"}, owned)
        self.assertEqual(len(owned), 6)
        self.assertIn({"at": ["hooks", "PreToolUse"], "value": HOOK}, owned)
        self.assertEqual(user["permissions"]["allow"], ["Bash(ls:*)"])

    def test_merge_twice_is_stable(self) -> None:
        once, owned = merge({"env": {"A": "1"}})
        twice, owned2 = merge(once, owned=owned)
        self.assertEqual(twice, once)
        self.assertEqual(owned2, owned)

    def test_deleted_keel_rules_come_back(self) -> None:
        once, owned = merge({})
        once["permissions"]["deny"].remove("Read(.env)")
        once["permissions"]["allow"].remove("Bash(keel search:*)")
        out, owned2 = merge(once, owned=owned)
        self.assertIn("Read(.env)", out["permissions"]["deny"])
        self.assertIn("Bash(keel search:*)", out["permissions"]["allow"])
        self.assertEqual(len(owned2), len(owned))

    def test_view_mode_is_the_users_once_set(self) -> None:
        once, owned = merge({})
        self.assertEqual(once["viewMode"], "focus")
        self.assertIn({"at": ["viewMode"], "value": "focus"}, owned)
        once["viewMode"] = "verbose"
        out, owned2 = merge(once, owned=owned)
        self.assertEqual(out["viewMode"], "verbose")
        self.assertNotIn({"at": ["viewMode"], "value": "focus"}, owned2)
        self.assertEqual(unmerge_settings(out, owned2).get("viewMode"), "verbose")

    def test_other_scalar_keel_wins(self) -> None:
        out, owned = merge({"keel-guard": {"enabled": False}}, {"keel-guard": {"enabled": True}})
        self.assertEqual(out["keel-guard"]["enabled"], True)
        self.assertEqual(owned, [{"at": ["keel-guard", "enabled"], "value": True}])

    def test_equal_user_entry_is_not_owned_and_survives_unmerge(self) -> None:
        user = {"permissions": {"allow": ["Bash(git status:*)"]}}
        out, owned = merge(user)
        self.assertNotIn({"at": ["permissions", "allow"], "value": "Bash(git status:*)"}, owned)
        left = unmerge_settings(out, owned)
        self.assertEqual(left, {"permissions": {"allow": ["Bash(git status:*)"]}})

    def test_unmerge_prunes_what_it_emptied(self) -> None:
        out, owned = merge({})
        self.assertEqual(unmerge_settings(out, owned), {})

    def test_unmerge_keeps_the_users_entries_and_edits(self) -> None:
        out, owned = merge({"env": {"A": "1"}, "hooks": {"PreToolUse": [USER_HOOK]}})
        out["permissions"]["allow"].append("Bash(ls:*)")
        left = unmerge_settings(out, owned)
        self.assertEqual(
            left,
            {
                "env": {"A": "1"},
                "hooks": {"PreToolUse": [USER_HOOK]},
                "permissions": {"allow": ["Bash(ls:*)"]},
            },
        )

    def test_entry_the_template_dropped_is_removed(self) -> None:
        out, owned = merge({})
        smaller: dict[str, Any] = copy.deepcopy(TEMPLATE)
        smaller["permissions"]["deny"].remove("Read(.env)")
        out2, owned2 = merge(out, smaller, owned)
        self.assertNotIn("Read(.env)", out2["permissions"]["deny"])
        self.assertEqual(len(owned2), len(owned) - 1)

    def test_named_hook_file_keeps_other_hooks_and_restores_enabled(self) -> None:
        template = {"keel-guard": {"enabled": True, "PreToolUse": [HOOK]}}
        user = {"other": {"enabled": True}, "keel-guard": {"enabled": False}}
        out, _ = merge(user, template)
        self.assertEqual(out["other"], {"enabled": True})
        self.assertEqual(out["keel-guard"]["enabled"], True)
        self.assertEqual(out["keel-guard"]["PreToolUse"], [HOOK])

    def test_no_user_file_owns_everything(self) -> None:
        out, owned = merge(None)
        self.assertEqual(out, TEMPLATE)
        self.assertEqual(len(owned), 6)
        self.assertEqual(unmerge_settings(out, owned), {})

    def test_type_mismatch_raises_naming_the_file(self) -> None:
        cases: tuple[object, ...] = (
            [],
            {"permissions": []},
            {"permissions": {"allow": {}}},
            {"permissions": None},
            {"hooks": {"PreToolUse": "x"}},
            {"viewMode": {"a": 1}},
        )
        for user in cases:
            with self.subTest(user=user), self.assertRaises(KeelError) as ctx:
                merge(user)
            self.assertIn("settings.json", str(ctx.exception))

    def test_non_ascii_and_key_order_survive(self) -> None:
        user = {"zeta": "é日本", "alpha": {"b": 1, "a": 2}}
        out, owned = merge(user)
        self.assertEqual(list(out)[:2], ["zeta", "alpha"])
        self.assertEqual(list(out["alpha"]), ["b", "a"])
        self.assertEqual(out["zeta"], "é日本")
        left = unmerge_settings(out, owned)
        self.assertEqual(json.dumps(left, ensure_ascii=False), json.dumps(user, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
