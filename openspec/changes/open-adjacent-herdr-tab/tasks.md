## 1. Adjacent tabs
- [x] 1.1 Wire the existing keys to a Python helper and document the behavior. Check config and test positioning by ID.
- [x] 1.2 Verify both shortcuts, focus, order and directory inheritance in an isolated Herdr session.

## Verification
- 1.1 Herdr config check and both shortcut tests passed, including reordered IDs, last position and a vanished source.
- 1.2 In isolated Herdr 0.9.5, Alt+/ on tab 3 changed 1 3 2 to 1 3 4 2 and focused 4 in /private/tmp. Alt+m then c on tab 2 appended and focused 5 in the repository directory.
