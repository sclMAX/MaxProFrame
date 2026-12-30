# Panels: left for 1.19.0
- Create Profiles leaves its hidden form (`_legacy_form`, 57 widgets) in memory each time it closes. No harm seen. Done: it
  goes with the form that is shown (about 1.5 MB each time).
- Link, with its attachment editor still open, makes a second link and raises "Active task dialog found".
  Done in PR #321.
