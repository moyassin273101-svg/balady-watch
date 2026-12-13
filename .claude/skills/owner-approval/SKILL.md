---
name: owner-approval
description: What to do when the AI review rounds are used up or no reviewer is available and an owner approval round (review.ps1 -OwnerApprove) is the only way forward; agents never run it, they hand the owner the exact command.
---

# Owner approval round

An owner approval is a round in `reviews/<branch>.md` signed with the owner's git
`user.name`/`user.email`, the reason and the commits it approves. The pre-push gate and CI
accept it like a review, and CI comments on the PR that it is an owner approval, **not an AI
review**. A code commit after it needs a new round. Full text: `docs/REVIEW_GATE.md`.

## Rules for agents
- **Never run `-OwnerApprove`.** Never write or edit an `owner` round, and never imitate
  its text. The script refuses non-interactive and coding-agent sessions on purpose.
- **Never ask for it on a security control** (gates, hooks, workflows, reviewer permissions,
  security tooling): those wait for a non-Claude AI round (skill `review-round`).
- It is the owner's choice, not a shortcut: ask only when the 3 AI rounds are used up, or
  every non-Claude reviewer is down on a docs/tooling-only change, or the change is trivial
  and the owner said so.

## What to do
1. Stop. Do not push, and do not make further commits.
2. Tell the owner, in plain words: the branch, the commits waiting (`git log --oneline
   <last reviewed>..HEAD`), why no AI round can cover them, and any `blocker`/`major` of the
   last round that the approval would override.
3. Give the exact command for the owner to type in an interactive terminal in this folder:
   ```powershell
   .\scripts\review.ps1 -OwnerApprove -Reason "<why, one line>"
   ```
   The script asks the owner to type the branch name to confirm.
4. After the owner ran it: commit the review file if the script did not, push, and say in
   the PR's review section that the last round is an owner approval and why.
