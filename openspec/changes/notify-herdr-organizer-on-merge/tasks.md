# Tasks

## 1. Worker
- [x] 1.1 Send the targeted action after a successful linked merge report, deduplicate attempts and prune closed workspaces.
- [x] 1.2 Verify the socket payload, eligibility, failure isolation and lifecycle with worker tests and strict OpenSpec validation.

## Verification
- All 23 tests passed with `python3 -m unittest discover -s tests -p test_herdr_gitlab_mr.py`. A temporary Unix socket received the linked workspace ID after publication. An error reply allowed the primary report to proceed. Expiry and transport failure caused no duplicate actions. Closing the workspace cleared its history.
- `openspec validate notify-herdr-organizer-on-merge --strict` passed. Live organizer integration is outside this worker change.
