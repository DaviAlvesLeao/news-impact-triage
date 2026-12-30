# 1. News source

- **Status:** open. No data has been collected.
- **Date:** 2026-12-29

## Context

The project needs about six months of headlines about one company, and a daily feed afterwards. The
first design used the Google News search feed.

## What we found

| Source | Finding |
|---|---|
| Google News search feed | **Ruled out.** The feed states it is only for personal feed readers and prohibits any other use. `robots.txt` also disallows its search path. |
| GDELT | Open data, but its API refused or timed out on almost every test request on 2026-12-29. Its terms were not confirmed. |
| Media Cloud | News archive for research, with an API and a weekly quota that covers this project. Coverage of Brazilian outlets and returned fields still need a real call. It does not grant rights over third-party headlines. |

## Consequences

- The Google News adapter must not be run, and is to be replaced before any collection.
- Whatever the source, publishing headlines is a separate question. The fallback is to publish
  links and labels only.
