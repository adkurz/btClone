# 0005: Crypt, OAuth and transactional dependency graphs

## Crypt and references

Use rclone provider metadata and native protected fields for Crypt passwords
and salt. Rclone owns backend validation and uses the selected configuration's
existing protection. The dependency view helps inspect references. Copy, rename
and delete use rclone's own definition operations.

## OAuth

Use the native setup dialog and the selected file for each provider step.
Send backend options and tokens through authenticated loopback RC JSON.
The explicit Authorize again action answers the initial refresh-token question.
Use the browser only for a supported rclone authorization continuation.

The owned async job supplies its loopback authorization URL via
`config/oauthstatus`. Validate it before opening the browser. Keep job IDs,
timeouts, masked manual token input and safe error presentation. Cancel stops
the job, and btClone reloads the selected file whether the job succeeds, fails
or is cancelled. The file may already contain an incomplete definition.
