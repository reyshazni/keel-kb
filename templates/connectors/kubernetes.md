# Probe hints: Kubernetes (kubectl, Helm, and other cluster CLIs)

- Identity: `kubectl config current-context` and `kubectl auth can-i --list` for the namespaces in scope.
- Inventory: namespaces in scope, then deployments and services per namespace: `kubectl -n <ns> get deploy,svc`.
- Detail: what each main workload does and who owns it.
- Example calls: `get`, `describe`, and `logs --tail=50` on one workload, with a short result.
- Rules: read only. Never `apply`, `delete`, `edit`, `scale`, `exec`, or `port-forward`. Name the contexts that are off limits.
