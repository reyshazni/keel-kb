# Graph relations reference

```mermaid
flowchart LR
  R[sales-handle-a-return] -->|next| P[sales-process-a-refund]
  P -->|part_of| R
  P -->|depends_on| L[finance-approval-limits]
  P -->|uses| POS[sales-pos-system]
  P -->|uses| O[data-orders]
  L -->|related| P
  P -->|mentions| T((term: Refund))
```

`bin/keel index` builds `.index/graph.json`. Nodes are docs and glossary terms. Edges come from three places.

| Relation | Set in | Meaning |
|---|---|---|
| `part_of` | frontmatter | This doc is a step or part of the target process |
| `depends_on` | frontmatter | Do or know the target first |
| `next` | frontmatter | The target is the following step |
| `uses` | frontmatter | This doc uses the target pointer card or data table |
| `related` | frontmatter | Related, no order |
| `supersedes`, `superseded_by` | frontmatter | Replacement chain |
| `links_to` | `[[id]]` in the body | Inline link, added when no `related` edge exists |
| `mentions` | glossary match in the body | Doc mentions a glossary term or alias |

## Commands

```sh
bin/keel graph neighbors sales-process-a-refund --depth 2
bin/keel graph neighbors refund                  # a glossary term
bin/keel graph path sales-handle-a-return --to finance-approval-limits
bin/keel graph orphans                           # docs with no edges
bin/keel graph export --format mermaid > graph.mmd
```

`path` prefers typed relations and uses `mentions` edges only when no typed path exists. Lint fails on a relation to an unknown id.
