# Email source: Gmail reader and council digest

Decided 2026-11-30 by the owner, after the knowledge-distillery thread and the `server` session weighed it. Nothing is built yet.

## Decision

The Gmail reader and the councillor email digest move to knowledge-distillery. Together they are the project's first standalone module, and they ship before the rest of the project is scoped. This replaces the 2026-10-14 server-ops decision ("Councillor email digest" in `server-ops/TODO.md`), which came before this project existed.

## Why

- Email is one more source. A separate digest in server-ops would repeat the filter, summarise and deliver steps that this project exists to do.
- One reader pulls several Gmail labels (newsletters, `council`, job alerts), so there is one OAuth client and one token to keep alive, not one per project.
- Rejected: keeping it in server-ops. That is ops infrastructure, and job-search would still need a second OAuth client.

## Conditions

1. **Token custody.** The OAuth token lives in `~/.config/server-ops/gmail/`. Every Claude session on the box is already blocked from that folder by the box-wide Read and Bash deny rules (`server-ops/security/claude-permissions.json`), so no rule change is needed. The sandbox `denyRead` covers it too, but only where the sandbox is enabled (edmonton-land-value so far). The owner runs the consent step himself, as a `!` command or over SSH, and the token is written straight there. Only the cron job, which runs as `opc` outside Claude, reads it.
   - Rejected: `~/.config/knowledge-distillery/`. Nothing denies that path, so this project's own auto-mode threads, which handle untrusted mail text, could read the token.
   - Deny rules match command text only. Without the sandbox, a session that runs the fetcher would read the token through Python. Test the fetcher against saved fixture messages, never against the live mailbox.
2. **Scope.** `gmail.readonly` grants read access to the whole mailbox, not one label. This is the most sensitive credential on the box after `gh`.
3. **Raw mail stays out of git.** It holds personal unsubscribe and manage links, and git history is permanent. Store raw messages on the box outside any repo. Commit only extracted text, with tracking and unsubscribe links stripped, to `knowledge-distillery-data`.
4. **Untrusted input.** The `+council` alias is guessable, so anyone can land mail under that label. Summarise with a tool-less `claude -p` and a JSON schema, with no tools and no network in the step that reads mail bodies.
5. **Cron.** It runs through server-ops: `monitor/stamp.sh <slug>`, a healthchecks check with the same slug, and a `health.sh` JOBS row. `server` owns those files, so send it the slug and the command. An expired token fails loudly.
6. **Review.** Run `/security-review` on the PR that adds the OAuth flow.
7. **Coupling.** job-search reads the reader's output files (one directory per label) and does not import this project's code.

## Before building

Check on Google's own pages:
- whether OAuth clients in "Testing" mode lose their refresh token after 7 days (unverified; from job-search's 2026-11-17 handoff). If they do, a weekly re-login rules out unattended cron.
- whether `gmail.readonly` is a restricted scope for a one-user unverified app.

Options for the access route are in the job-search repo's research scope doc (§4.4, item A4) and in the owner's 2026-11-15 build-or-buy research reply for job-search (§5). Neither has been verified.
