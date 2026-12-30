## Agent skills

### Issue tracker

Issues are tracked in GitHub Issues (`MazenHassanDev/egpartpicker`) via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

Default vocabulary: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `CONTEXT.md` and `docs/adr/` at the repo root. See `docs/agents/domain.md`.

## Ticket workflow

Each ticket gets its own branch and pull request. Never commit ticket work directly to `main`.

1. Only start a ticket whose blockers are all closed.
2. Branch from the latest `main`, named `<issue-number>-<short-slug>` (e.g. `3-browse-products`).
3. Implement the ticket, run the full test suite, and commit to that branch.
4. Push the branch and open a pull request whose description includes `Closes #<issue-number>`.
5. Stop there. The maintainer reviews and merges; never merge a pull request yourself.
