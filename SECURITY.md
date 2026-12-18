# Security policy

## Supported versions

Security fixes go into the latest release. Update with `git pull` (then `./run.sh --rebuild`) or
`docker compose pull`.

## Reporting a vulnerability

Please report it privately, through GitHub's private vulnerability reporting: open the repository's **Security** tab
and choose **Report a vulnerability**. Do not open a public issue.

Include what is affected, how to reproduce it, and the impact you expect. You will get an answer within a week. Once a
fix is released, the advisory credits you unless you would rather stay anonymous.

## Threat model

ServeCheck is a tool each person runs on their own machine, with their own API keys. There is no hosted service and
no account. What it protects:

- **Your keys.** They are read from your `.env` or environment only, held as secret values that do not print, and
  sent only to the provider they belong to, in request headers (never in a URL). Errors from a price refresh are
  reduced to an HTTP status and host, and any configured key found in another message is masked, before it is logged,
  stored or shown in the UI. `servecheck setup` reads keys with hidden input, never echoes them, and saves `.env`
  readable only by you. `.env` is ignored by git.
- **Your local server, from web pages you visit.** ServeCheck listens on `127.0.0.1` only, and refuses requests
  whose `Host` is not `localhost`, `127.0.0.1` or `::1` (blocking DNS rebinding) and writes whose `Origin` is another
  site (blocking cross-site requests). A Content-Security-Policy restricts the UI to its own scripts.
- **Your disk.** A model id must match the `org/name` pattern before it is used in a URL or a cache path, request
  bodies and uploads are size-limited, and the model config cache is bounded.

ServeCheck makes outbound requests only to the price providers you have enabled and to `huggingface.co`.

## Scope

In scope: the ServeCheck code in this repository and the container image built from it, including the
`run.sh`/`run.ps1` scripts.

Out of scope: exposing ServeCheck to a network yourself (`--host 0.0.0.0` with `SERVECHECK_ALLOWED_HOSTS` widened;
it has no login by design), vulnerabilities in dependencies that ServeCheck does not make reachable (report those
upstream), and the security of the provider APIs themselves.
