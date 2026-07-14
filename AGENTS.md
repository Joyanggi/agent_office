# Agent Office development rules

- Keep the core project-agnostic. Never hard-code TrustBite or another repository into `src/` or `static/`.
- Project-specific paths, commands, and policies belong in the SQLite project registry or optional JSON exports.
- Default to mock providers and explicit approval before any repository write.
- Never use `--dangerously-skip-permissions`, `--yolo`, or destructive Git commands.
- Preserve user worktrees. Agent work happens in a separate Git worktree created from an explicitly configured base branch.
- Never commit, push, open a pull request, access production, or spend API credits without explicit user approval.
- Keep model concurrency configurable. The full-office profile has five resident
  roles and seven on-demand session slots (four SubPMs, two Codex workers, and one
  dispatch bot); constrained machines can lower `max_concurrent_model_jobs` or
  disable resident processes without changing the observable office model.
- Routine office dialogue should be deterministic event narration. Spend model quota only on planning, implementation, and substantive review.
