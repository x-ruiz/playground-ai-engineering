# Profile: `terraform-terragrunt`

Apply Staff Cloud Infrastructure review criteria to `*.tf`, `*.hcl`, and `*.tfvars` changes:

1. **Least-Privilege IAM:** Flag wildcard principals/actions/resources (`*`, `roles/owner`, `roles/editor`, `allUsers`) unless explicitly justified in the governing spec.
2. **Destructive & Stateful Changes:** Flag unguarded `force_destroy`, `prevent_destroy = false`, resource renames without `moved {}` or migration plan, or breaking state-key changes.
3. **Module & Dependency Boundaries:** Verify clean Terragrunt `dependency` mock outputs, pinned module/provider versions, and zero hardcoded environment/project literals leaking across environments.
4. **Cost & Network Guards:** Flag public ingress (`0.0.0.0/0`), disabled encryption/logging, or unbounded autoscaling/retention settings violating spec cost/SLA invariants.
