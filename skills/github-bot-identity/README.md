# GitHub Bot Identity

Agents open PRs, comment, and reply to reviews as their own GitHub App bots instead of as you (agent-facing rules: [`SKILL.md`](./SKILL.md)). Setup is one-time per bot and needs one browser click to create each App. Run the commands from the repository root.

```bash
# 1. Put gh-bot on PATH
ln -sf "$(pwd)/skills/github-bot-identity/scripts/gh-bot" /opt/homebrew/bin/gh-bot

# 2. Create each App (opens your browser; click "Create GitHub App", then install it on your repos)
python3 skills/github-bot-identity/scripts/create_app.py --bot claude       --name x-ruiz-claude       --preset ai-agent
python3 skills/github-bot-identity/scripts/create_app.py --bot agy          --name x-ruiz-agy          --preset ai-agent
python3 skills/github-bot-identity/scripts/create_app.py --bot sdd-reviewer --name x-ruiz-sdd-reviewer --preset sdd-reviewer
python3 skills/github-bot-identity/scripts/create_app.py --bot promotion    --name x-ruiz-promotion    --preset promotion

# 3. Verify each bot can mint a token
gh-bot list
gh-bot claude whoami

# Use: prefix any GitHub write with the bot key (reads and `git push` stay as you)
gh-bot claude pr comment 12 --body "..."
```

| Preset | For | Permissions |
| :--- | :--- | :--- |
| `ai-agent` | Coding-agent bots (Claude Code, agy, future AI bots) | Metadata read · Contents, Pull requests, Issues, Actions write · Checks read |
| `sdd-reviewer` | [SDD PR Reviewer](../../agents/sdd-pr-reviewer/README.md#setup-onboard-a-repository) CI bot | Metadata read · Contents read · Pull requests write |
| `promotion` | CI Promotion PRs ([`platform_gcp_org_bootstrap`](https://github.com/x-ruiz/platform_gcp_org_bootstrap) syncs its ID and key from `~/.config/gh-bot/promotion/` to CI repos) | Metadata read · Contents write · Pull requests write |

- Credentials (App ID + private key) live only in `~/.config/gh-bot/<bot>/` (key mode `600`) and are never committed. Webhooks are off.
- **Adding a new AI bot:** run `create_app.py` with a new `--bot` key and `--preset ai-agent`, install it, then have that agent prefix GitHub writes with `gh-bot <key>`.
- The reviewer bot is used from CI rather than locally: `sdd-pr-review onboard` copies its credentials into each repository ([Spec 02](../../agents/sdd-pr-reviewer/specs/02_repo_onboarding.md)).
