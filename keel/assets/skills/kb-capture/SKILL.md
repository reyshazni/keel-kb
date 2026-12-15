---
name: kb-capture
description: After a discussion, store only the decisions and facts the user explicitly stated into the KB. Use without being asked when a discussion reaches decisions, agreed facts, or an agreed list of open questions or blockers worth keeping (the skill asks before storing anything), when the user wraps up ("deal", "done", "that is it"), or on /kb-capture, "capture this". Example triggers in other languages: Spanish "listo, guárdalo". Indonesian "oke itu aja", "simpan hasil diskusi ini".
---

# kb-capture

1. List, as bullets, only statements the user made or explicitly confirmed in this conversation ("yes, do that" counts for the specific thing confirmed). Exclude your own suggestions, options the user did not pick, and brainstorming.
2. Show the list and ask: "Store these? Edit anything?" Wait for approval.
3. For the approved bullets, pipe the user's original wording (quote their messages) into `keel capture --title "<topic>"`.
4. Continue with the `kb-add` flow from step 2 (search, decide, write, validate, then save the way `mode` in `keel.yaml` says). In its decide step:
   - A decision goes to `keel new decision --domain <d> --slug <s>`, with who decided and when.
   - Open questions or blockers go to one `note` in the domain, one bullet each, with the owner and the date.
