# TaleemOS model handoff kit

This folder contains planning material only. Copy it into the root of a repository you control. Do not replace existing project files or a tracker already in progress.

1. Read Implementation_Plan.pdf or Implementation_Plan.md. The original requirements are in Specification.pdf and its matching searchable Markdown text.
2. Run `python3 taleemos-plan/check.py` from the repository root. No Python dependencies are needed. Without Python, inspect tasks.json and progress.json manually.
3. Give a coding model access to a safe checkout. Begin with tickets/T01.md and the source specification. If using separate chats, attach the current code or relevant files as well. Do not request the entire project in one prompt.
4. The integrator is the only writer of progress.json. Set the selected task to active and assign an owner. Move the task to review after implementation. Set blocked with a reason if acceptance cannot be verified.
5. Copy handoffs/TEMPLATE.md to handoffs/T01.md (or the current ID). Record actual tests, outcomes and remaining work. Have an independent model review the candidate revision. Resolve findings, then re-run the checks on the integrated change.
6. Set done only after acceptance. Record the actual integrated Git hash in revision and the handoff file or CI link in evidence. Commit tracker updates separately so the reference remains stable. Never invent a hash.
7. Run the checker again. A ready task means its listed engineering prerequisites are recorded as complete. It does not mean the school approved live data or messaging. Review evidence yourself.
8. Only T53 through T58 may be deferred with a named product owner and reason. Defer both T53 and T54 if omitting online payments. An extension may be reviewed individually without waiting for others. T59 and T60 close the selected scope. The four future features do not have build tickets.

## Contents

- tickets/ contains 60 model-ready prompts with acceptance criteria.
- tasks.json records scope, dependencies, original milestones and specification references.
- requirements.json maps all 100 source rows to a primary ticket or an explicit future status.
- progress.json starts at zero. check.py reads the tracker and does not run the application, tests or Git.
- handoffs/ holds the reusable template. Review and continuation prompts are in plan section 23.

Keep the plan versioned. Do not upload a repository containing secrets, real school records, backups or personal data. Treat a new model as a fresh collaborator with no memory of previous sessions.
