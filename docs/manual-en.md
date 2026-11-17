# btClone – User manual

With btClone, you can manage connections to cloud storage, servers, and other
storage locations that rclone supports. You can mount these locations as drives
or folders in Windows File Explorer. Transfers can use local folders and remote
locations as sources and destinations. For recurring tasks, save the folders and
settings in a profile. You can run transfer profiles on a schedule.

## Contents

[TOC]

## Requirements

- Windows 11 (x64)
- The btClone setup file. It includes the Python runtime.
- A compatible Windows x64 version of rclone. rclone connects to storage
  locations and performs mounts and transfers.
- WinFsp for mounts in File Explorer. Configuration management and transfers
  require only rclone.

Set up rclone and, if needed, WinFsp separately. The **Help** menu offers
**Rclone instructions** and **WinFsp instructions**. These open the installation
instructions in your browser.

## Installation

1. Run `btClone-<version>-setup-windows-x64.exe`.
2. Choose the setup language and, if you want one, a desktop shortcut.
3. Finish installation and open btClone from the Start menu.

Setup installs btClone for the current Windows user and runs with standard user
permissions. The default folder is `%LOCALAPPDATA%\Programs\btClone`. For a new
installation, choose an empty folder. To update, choose **File > Exit application**
and wait for btClone to close. Run the new setup file and use the same installation
folder.

## First launch

1. If you have yet to select rclone or the saved selection is unavailable,
   btClone opens **Installations** automatically. Select the installation you
   want and choose **Use selection**. If your installation is missing from the
   list, select the existing program file with **Choose rclone.exe**. If you
   still need to install rclone, install it separately, then choose
   **Search again** or select the program file directly.
2. Once rclone is ready, btClone opens **Configuration** automatically if you
   have yet to set up a configuration. Choose **Set up configuration** and
   select the file btClone should use. If you closed the dialog, reopen it via
   **Tools > Configuration**.
3. Once the configuration is ready, **Remotes** shows the existing entries.
   You can test an entry or add a remote there.

### Choose a configuration

| Choice | What it does |
| --- | --- |
| **Use rclone's default file** | rclone finds the location of its default configuration. During first-time setup, you can create a new file there if one does not already exist at that path. |
| **Choose an existing file** | You specify the location of an existing file. |
| **Create a new file** | You create a configuration and choose where to save it and how to protect it. |
| **Import a file as a private copy** | btClone copies the existing remotes into a separate file and uses that copy. |

A file opened directly stays in its original location. Rclone saves remote
changes and refreshed sign-in tokens in that file. Other applications that
share the file see the changes when they read it again. btClone reads the file
at startup and uses its current contents for new rclone operations. Choose
**Reload remotes** in the **Remotes** list context menu, or press **F5** or
**Ctrl+R**, to refresh the display after changes outside btClone or retry
after a load error.

When you enable or remove configuration encryption or change its password,
btClone backs up your configuration and rclone updates the selected file.

On Windows, rclone can replace an external configuration file when saving it.
The replacement can inherit broader access permissions from its folder than
the original file had. Check who has access to the folder, especially when
using an unencrypted configuration.

To switch configurations, stop active mounts and transfers, then choose
**Tools > Configuration > Change file**. Saved mount and transfer profiles stay
associated with their original configuration. If a profile becomes unavailable
after you switch, switch back or edit the profile and select its remotes again.

When you first use an encrypted file, confirm the selection and enter the
**Existing configuration password**. btClone saves it in Windows Credential
Manager for your account on this computer. Keep a separate copy of the password.
You will need it to use the file on another computer or under a different
Windows account. For an unencrypted file, confirm your choice without entering a
password. Treat the file as confidential because it can contain credentials and
keys.

## Main window

| Tab | What you can do |
| --- | --- |
| **Remotes** | Add, edit, test, and inspect remotes in the active configuration. |
| **Mounts** | Manage profiles, mount and unmount storage locations, and check uploads. |
| **Transfer profiles** | Edit profiles, preview changes, and start transfers. |
| **Transfer history** | Review previews and completed runs. |
| **Overview** | Check the selected rclone installation, WinFsp, and configuration status. |
| **Activity (Ctrl+L)** | Read and copy recent messages and errors. |

Open the context menu for a list with right-click, `Shift+F10`, or the Menu
key. Its commands depend on the selected entry and the current state.
The menu bar contains **File**, **Tools**, and **Help**. Under **Tools** you
can open **Installations**, **Configuration**, and **Preferences**. In the
installed application, **Help > User manual** opens this
manual in your browser, even without an internet connection. **Help > View
changelog** opens the release notes. `F1` opens help for the current area.

Use **File > New** to create a remote, a mount or a transfer profile. The
mount list context menu shows **Mount** for an unmounted profile and
**Unmount** while a mount process is active. Unavailable commands are disabled.

## Manage remotes

A *remote* is rclone's term for a named connection to a storage location. A
remote might connect to a cloud account, an SFTP server, or an encrypted folder.

1. Choose **File > New > Remote** (`Ctrl+N`).
2. Enter a name and choose **Next**. If the name is already used, correct it
   in the same dialog. Then search for the provider's name or abbreviation.
3. Fill in the settings. Use **Change type** to pick another storage provider
   while keeping the name. Enable advanced settings to see more options.
4. Choose **Next** to start setup directly in the selected file. Answer any
   provider questions and check which account you use if asked to sign in in
   your browser. **Remote added** confirms success. If setup fails,
   **Remote setup failed** shows the details. Rclone can save settings during setup.
   After an error or cancellation, check **Remotes** for an incomplete entry.
   You can edit or remove it there.
5. Choose **Test** in the remote's context menu to see whether rclone can
   list a directory. An empty directory can pass the test.

You can edit, rename, or duplicate remotes, or choose **Authorize again** when
needed. If an SFTP connection fails because of an unknown or changed host key,
btClone can show the key for review. Choose **Trust SSH host key** in the remote's
context menu if the command is available. Check the host and port and compare
the displayed fingerprint with the server operator's information through an
independent, trusted channel. Save the key only after that check. This replaces the remote's
previous host key setting. Test the remote again afterward.

Before renaming or removing a remote, choose **Dependent remotes** in its
context menu to see which other remotes refer to its name, such as a Crypt
remote. Those references keep the old name and may stop working. Saved profiles follow a
rename made in btClone. After removing a remote, choose a replacement in any
affected profile. **Remove** in the remote's context menu deletes the
definition from the configuration file. Your files remain at the storage location.

A running mount keeps the configuration it loaded when it started. Choose
**Remount** to start it again with the current settings.

When editing a WebDAV remote, the protected `headers` field appears blank.
Leave it blank to keep saved headers, or enter a replacement in rclone's
comma-separated name and value format.

### Encrypt files with Crypt

When adding a remote, choose **crypt** to have rclone encrypt files you store
through it. Select an existing remote as the underlying location and use a
separate, empty folder if possible. Setting up a Crypt remote leaves existing
files in their original form. Keep your Crypt credentials safe so you can read
the encrypted files later.

Encrypting the configuration file protects the connection settings it contains.
Use Crypt separately to encrypt the files at the storage location.

## Mount storage locations

1. Select the remote you want and choose **File > New > Mount** (`Ctrl+M`).
   You can also choose **Add mount** from the mount list context menu and
   select the remote in the profile.
2. Name the profile. Leave **Remote directory (empty for root)** blank to mount
   the remote's root directory.
3. Under **Mount target type**, choose **Automatic drive letter** or select
   **Drive letter** and pick a free letter. To mount a folder, choose
   **Folder (must not exist)**. Enter an existing local NTFS folder in
   **Parent folder** or use **Choose parent folder...**. Under **New folder name**,
   use the suggestion based on the profile name or enter your own name. The
   resulting folder must not exist yet. btClone uses **Fixed disk** mode for
   folder mounts. When adding a profile, **Folder mount status** tells you if
   Windows blocks the folder target or the policy could not be read. If folders
   are blocked, choose an automatic or a free drive letter.
4. Save the profile. Select it in **Mounts** and choose **Mount** in its
   context menu.
   Once its status is **Mounted**, you can choose **Open in Explorer**.

Explorer uses the profile name as the drive label the next time you mount it.
Characters such as colons and slashes become spaces, and long names are
shortened. If no usable text remains, the label is **btClone**. For a network
drive, Explorer also shows the server name.

New profiles use **rclone defaults**. Choose a preset or enter specific
cache settings under advanced settings. **General purpose** caches reads and
writes. **Conservative** caches writes. **Read-only** prevents writes through
the mount. Open files and pending uploads can exceed the selected cache limit.

### Unmount and resume after an interruption

1. Save your work and close files and applications using the mount. Select the
   profile and choose **Unmount** in its context menu. Confirm that you are
   ready to unmount.
2. An upload that is already running keeps the mount active. Wait for it to
   finish and try again. **Cancel unmount** in the mount list context menu
   cancels the operation before btClone sends the stop request.
3. If writes are queued or their status is uncertain, btClone can unmount and
   keep the cache and recovery record. **Mount details** shows the last observed
   upload status. Earlier errors, including errors from a file deleted during
   upload, appear under **Failed** and require no user action.

**Unmounted (resume)** indicates a retained cache. Choose **Mount** to
start rclone with the current configuration and that cache. **Remount** and
enabled login mounts use the same behavior. Rclone can resume pending uploads
and overwrite newer files. If you changed the remote's storage location,
pending uploads can go to the new location.

**Force stop** is available separately. Confirm only if you accept that
unuploaded changes may be lost. btClone keeps the cache for recovery.

### Delete the cache of an unmounted profile

To start with an empty cache, select the unmounted profile and choose
**Delete cache** in its context menu. Confirming permanently deletes the
profile's known local cache files and any unuploaded changes in them. After cleanup succeeds, the recovery record is cleared. Choose **Mount**
to use the same profile and settings with a fresh cache.

To remove an unmounted profile with a retained recovery record as well as its
cache, choose **Resolve problem** in its context menu, then **Force remove
profile** in the dialog. Both actions preserve cloud data. If cleanup is interrupted or a cache file is locked, close
any applications using the cache and retry the same command. Recovery is blocked
once cache cleanup has begun.

### Check a running mount

btClone monitors running mounts in the background. When a mount reports a
problem, choose **Resolve problem** in its context menu, then **Check status**
in the dialog to refresh its status.
While rclone is still running, **Recheck and reset attempts** checks the current
process immediately, even after all automatic attempts have been used. The
process keeps running. Automatic recovery pauses for this mount. Choose
**Enable automatic recovery** in the profile's context menu to reactivate it.

When rclone confirms a retry, the **Status** column shows **Waiting to retry
upload** or **Retrying upload**. The failed count remains visible in **Write-back**.

The **Upload progress** column sits to the right of **Write-back**. Its
percentage is based on the combined size of queued, running and completed
uploads in the current period and can drop when you add files. Once all uploads
finish, the column shows **None**. The current combined speed of running uploads
appears next to the percentage when available. The speed can still be shown
when the percentage is **Unknown**, for example during a streaming upload whose
total size is unknown.

**VFS queue and capabilities** in the mount profile's context menu shows
individual queued files when the queue is available. If the detailed queue is
unavailable, check the aggregate counters in **Mount details**. To reread a stale directory listing, use **Refresh
root directory** for the root or **Forget directory metadata** to discard cached
listings. Close programs using the mount before forgetting metadata. btClone
checks that writes have cleared and preserves cached file contents.

### Mount automatically

In btClone Setup, select **Start btClone automatically when I sign in**. Keep
this option selected when updating if you want login startup to continue. To
remove the shortcut later, rerun Setup and clear the option. In the mount
profile, enable **Mount automatically when btClone starts with Windows**.
**Automatic recovery** is a separate per-profile option for certain interruptions
during operation. Both options are visible above **Show advanced settings**.

## Transfer files

Choose **File > New > Transfer profile** (`Ctrl+T`). In **Transfer profiles**,
you can also open **Add transfer** from the list context menu with right-click,
`Shift+F10` or the Menu key, including when the list is empty. Choose the
operation and select a local folder or remote for both source and destination. For a
remote, enter a directory relative to its root, such as `Photos/2026`. Leave
the directory field blank to use the root. rclone transfers the contents of the
source directory directly into the destination directory. For example, if
`Photos/2026` contains `Picture.jpg` and the destination is `Archive`, the file
goes to `Archive/Picture.jpg`.

| Operation | What it does |
| --- | --- |
| **Copy** | Transfers missing and changed files. Files with the same name can be overwritten at the destination. Extra destination files stay in place. |
| **Move (remove source files)** | Transfers files and removes them from the source after a successful transfer. Source files with identical copies already at the destination are also removed. |
| **One-way sync (delete destination-only files)** | Makes the destination match the source. Files found only at the destination can be deleted. |
| **Bisync (bidirectional synchronization)** | Synchronizes changes in both directions. Changes and deletions can propagate to either side. |

Under **Show advanced settings**, you can include or exclude files with filters
and specify a backup directory for previous file versions. For Copy, Move, and
One-way sync, the backup directory must be on the same file system as the
destination, for example on the same remote. It must be separate from both the
source and destination directories. For Bisync, you can choose a separate backup
directory on each side's file system. The backup directories must also be
separate from each other. Leave a backup directory field blank to turn off
version backups for that side.

With **One-way sync**, you can limit the number of files that can be deleted at
the destination. `0` blocks deletions and `-1` allows unlimited deletions. Bisync
uses a separate percentage limit on each side. Leave that field blank to use
the selected rclone version's default.

### Run or preview a transfer

Select the saved profile and choose **Run now** from its context menu to start
with the current configuration. To preview changes first, use these steps.

1. Save and select the profile. Choose **Review and start** from its context menu.
2. Check the directories and operation on **Summary**. **Planned changes**
   shows expected creations, overwrites, and removals for Copy, Move, and
   One-way sync. `Ctrl+F` opens the name and path search there. For Bisync, read
   the **Dry-run report** on **Summary** or on its own tab and check both sides.
3. Choose **Start this transfer** if the preview matches your expectations.
   Mounts and transfers can run at the same time. Open files and pending uploads
   can affect the transfer.
4. Go to **Transfer history** and open **Run details** for the selected
   run to review the result and messages.

btClone keeps the newest 200 preview and transfer entries, including failures.
Use **Older runs** and **Newest runs** to browse the history. Older entries are
removed automatically, with the latest entry for each saved profile retained.

The preview shows expected changes before the actual transfer. It is valid for
up to five minutes. If it expires, choose **Refresh preview** and review the new
result. At launch, rclone uses the current configuration and compares both
sides again. Refresh the preview if you edit a remote involved in the transfer
after reviewing it. Avoid other changes to the directories during preview and
transfer. If you cancel a running transfer, the changes already made stay in
place.

### Set up and recover Bisync

For the first run, select the saved Bisync profile and choose
**Initialize / resync Bisync** in its context menu. Choose which file version
rclone should prefer when versions differ. In Bisync settings and reports, **Path1** is
the source and **Path2** is the destination. A resync merges the two directories
and establishes the baseline for comparison. It can overwrite files and bring
back files previously deleted from one side. Back up important data on both
sides first and read the **Dry-run report** before confirming. Rclone can omit
changes or leave their direction unclear in a Bisync dry run. A skipped copy
can also produce an apparent deletion in the report. Review the paths on both
sides before starting.

After initialization, choose **Run now** for regular runs or **Review and
start** for a preview. btClone keeps a baseline for each profile. If you change
directories or filters, you need a new baseline. After an interruption, read
**Run details** and check both sides before deciding how to recover. Start any
resync manually.

If you enable **Check access using the test file on both sides**, create a file
named `RCLONE_TEST` at the same relative path in both directories before the
first dry run. If you specified a different test file name, use that name. Make
sure your filters allow the test file on both sides.

## Set up schedules

Select a saved profile and choose **Schedule** in its context menu. Select
**Enable this schedule**, choose a trigger, and save with **OK**.

| Trigger | When it runs |
| --- | --- |
| **Interval** | Repeats after the specified number of minutes. |
| **Daily at a local time** | At the specified time (`HH:MM`) in the local Windows time zone. |
| **Windows login** | When btClone starts at Windows login. Select **Start btClone automatically when I sign in** in btClone Setup. |
| **After a successful transfer** | When another selected profile completes an actual transfer successfully. |

With **Run transfers automatically without confirmation**, btClone runs the
saved profile directly with the current configuration when the schedule is due.
Editing a remote can change the storage location used by the next run. The
schedule stays enabled after such an edit. A transfer can overwrite, move, or
delete files. Bisync can affect both sides. Initialize Bisync before its first
scheduled run. With automatic execution disabled, btClone runs a preview. See
**Transfer history** for the report.

1. **Save the profile.** Saving changes to a transfer profile pauses its enabled
   schedule.
2. **Re-enable the schedule.** Open **Schedule** from the context menu of the
   profile you just saved. Review its settings on the **Profile** tab. On
   **Settings**, select **Enable this schedule** and confirm with **OK**. For
   unattended runs, also select **Run transfers automatically without
   confirmation** before confirming.

btClone must stay running for schedules to work. You can leave it in the
notification area. A due schedule waits while a transfer is running. If a daily
or interval schedule misses several times, btClone can combine them into one
run. Errors can pause the schedule, for example if a required remote is missing
or the file cannot be unlocked. Check the **History** in the **Schedule**
dialog and the **Run details** on the **Transfer history** tab. Resolve the
issue, then enable and save the schedule again.

## Preferences

Open **Tools > Preferences** with `Ctrl+,`.

- Under **General**, set the interface language, size display unit, and close
  behavior. Use **Notifications for mounts and transfers** to choose when btClone
  notifies you. **Errors only** also shows Windows notifications for mount
  problems. **Completion and errors** adds notifications when mounts are ready
  or safely unmounted. In quiet mode, review mount status and Activity or open
  transfer history.
- Under **Design**, choose light or dark appearance, or follow the Windows
  setting.
- Under **Mounts**, enter the absolute path of an existing folder in
  **Default parent folder** or use **Choose parent folder...**. After you save,
  btClone suggests this parent for new profiles when you select a folder target.
  You can change it in each new profile. Clear the setting to start with an
  empty parent field. Existing profiles keep their saved targets.
- Under **Keyboard shortcuts**, edit or record the global shortcut to show and
  hide the window. The default is `Ctrl+Alt+Shift+C`.

**Apply** saves the settings and leaves the dialog open. **OK** saves and closes
the dialog. To apply a new language or appearance, exit and reopen btClone.

## Notification area and exit

Choose **File > Hide to notification area** to hide the main window. If you have
enabled **Close window to notification area** in **Preferences**,
closing the window also hides it. Active mounts and schedules continue to run.
Use the btClone icon in the Windows notification area or the global shortcut to
reopen the main window.

To exit btClone completely, choose **File > Exit application** (`Ctrl+Q`). If a
transfer is running, wait for the result or choose **Cancel transfer** in the
**Transfer profiles** list context menu. Wait for cancellation to finish. If
mounts are active, btClone asks before unmounting them. If safe unmounting is blocked, btClone stays open so you can
check upload or file status.

When Windows shuts down, restarts, or signs you out, btClone pauses scheduled
starts and tries to unmount active mounts automatically. Writable mounts with
the VFS cache off or in minimal mode require you to confirm that files and
programs are closed. When Windows reports that btClone is unmounting its
drives, allow up to 30 seconds for the stop. If btClone asks you to cancel
shutdown, choose **Cancel**. The **Windows shutdown paused** dialog explains
what needs attention. For an active transfer, wait for it to finish or choose
**Cancel transfer** in the **Transfer profiles** list context menu. Wait for
cancellation to finish. For a blocked mount, save your changes, close files
and programs using the mount, and wait for uploads.
Choose **Retry safe unmount** or use the **Mounts** tab. If btClone finishes
unmounting in the background, the status tells you when to start Windows shutdown
again. An automatic stop without confirmation that files are closed keeps the
cache recovery record for writable cached mounts. Forcing shutdown can interrupt
transfers and uploads.

## Data, backups, and uninstalling

btClone usually stores settings, profiles, and run history under
`%LOCALAPPDATA%\btClone`. Configurations managed privately by btClone may be
stored under `%APPDATA%\btClone`. The path to the active rclone file is shown in
**Tools > Configuration**.

In **Tools > Configuration > Backups**, you can back up the active rclone
configuration, export a copy, or restore a backup of that configuration.
Choose **Create backup** if you want to keep a copy before editing remotes.
When you change the file's protection or restore over a working configuration,
btClone first backs up the active file with its existing protection.

An older encrypted backup may require the password in use at the time.
Restoring a backup returns the remote definitions and credentials to their
saved state. Check the displayed path and backup date before confirming.

Choose **Tools > Configuration > Encryption** to change how the configuration
file is protected. Close files on mounted drives and finish any active
transfers first. btClone must be able to unmount active mounts safely before
changing protection.

### Uninstall btClone

1. Check that all uploads have finished. Choose **File > Exit application** and
   wait for btClone to close.
2. In Windows, open **Settings > Apps > Installed apps** and uninstall btClone.
   This also removes the startup shortcut created by Setup.

By default, uninstalling keeps your user data. Optional cleanup removes
settings, profiles, registered configurations in btClone's AppData folders,
backups, saved configuration passwords, and caches owned by btClone. Any
pending writes in those caches are lost. Configurations stored outside those
folders, rclone, WinFsp, and files at your storage locations are preserved.

## Accessibility and keyboard controls

btClone uses native Windows menus, lists, and dialogs. Use `Tab` and `Shift+Tab`
to move between controls. When the tab bar has focus, use `Left Arrow` and
`Right Arrow` to switch tabs, then press `Tab` to reach the selected tab's
controls. In lists, press `Enter` to open details for the selected item. You can
select and copy messages in details dialogs and in **Activity** with the keyboard.

| Key | Action |
| --- | --- |
| `Shift+F10` or the Menu key | Opens the same context menu as right-clicking. |
| `Ctrl+N` | Adds a remote. |
| `Ctrl+E` / `F2` | Edits or renames the selected remote on the **Remotes** tab. |
| `Ctrl+M` | Adds a mount. |
| `Ctrl+T` | Creates a transfer profile. |
| `F5` or `Ctrl+R` | Reloads the configuration in **Remotes** and in the **Configuration** dialog. In **Installations**, it runs **Search again**. |
| `Delete` | Removes the selected item after confirmation if the action is available. |
| `Ctrl+L` / `Ctrl+,` | Opens Activity or Preferences, respectively. |
| `F1` | Opens help for the current area. |
| `Alt+F4` / `Ctrl+Q` | Closes the window according to your preferences or exits btClone, respectively. |

## Troubleshooting

### rclone cannot be found

Open **Tools > Installations** and choose **Search again**, or specify the path
with **Choose rclone.exe**. If you moved or replaced rclone, check the displayed
version and confirm the correct selection. See **Installation details** in
**Overview**.

### The configuration is locked, missing, or changed

Open **Tools > Configuration** and compare the displayed path with the location
of your file. The dialog offers an action for the current state.

- **Save existing password** checks the current password and saves it again if
  btClone can open the file with it.
- **Review changed file** lets you check a changed default path, for example,
  and explicitly accept the file. For an ordinary refresh of remotes in the
  same file, choose **Reload**.
- **Restore from backup** offers recovery for a missing or damaged file. Check
  the displayed path and available backups before continuing.

If a password change was interrupted, enter the password that currently opens
the file. To use a completed file from an interrupted creation or import, choose
it as an existing configuration.

To review retained temporary configuration files, open **Work files** in the
Configuration dialog. Use **Next page** to browse and **Refresh** to return to
the first page. **Show only removable files** filters the list. A page can be
empty even when **Next page** is available.

Select unused entries on the current page and choose **Remove selected files**
above the list. The selection details explain when removal is unavailable.
After confirmation, btClone checks each entry again, shows the results, and
returns to the first page with the current filter.

Recognized work files with missing or outdated receipts and empty operation
folders can be removed after an additional warning in the confirmation. Active
files, recovery data and folders with unexpected contents are protected.

### A drive cannot be mounted or unmounted

Check that WinFsp is available, the drive letter is free, and the remote passes
its test. Run btClone with standard user permissions so the mount is available
in the same session as File Explorer. If unmounting is blocked, open
**Mount details** and check for a running upload. Save and close files and
applications using the mount before retrying. If disk space is low, free space
outside the affected cache. Keep the cache if you plan to recover unuploaded
changes. After recovery, verify the affected files at the remote location.

### A preview or transfer fails

Select the entry on the **Transfer history** tab and open **Run details** with
`Enter` or from the entry's context menu. Check the reported paths, permissions,
filters, and deletion limits. If the transfer itself failed, some changes may
already have been made. Resolve the issue. Use **Review and start** if you
want a fresh preview before retrying.

### The main window is hidden

Check the Windows notification area, including the hidden icons if needed.
Use the btClone icon or the global shortcut. If the shortcut is already in use,
open btClone again from the Start menu. In the reopened window, choose a
different combination under **Tools > Preferences > Keyboard shortcuts**.
