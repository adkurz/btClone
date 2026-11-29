# btClone – User manual

Use btClone to manage connections to cloud storage, servers, and other storage
locations supported by rclone. You can make these locations available as drives
or folders in Windows File Explorer. These are called **mounts**. For transfers,
you can use local folders and connected storage locations as the source and
destination. For recurring tasks, save the folders and settings in a profile.
You can run transfer profiles on a schedule.

## Contents

[TOC]

## Requirements

- Windows 11 (x64)
- The btClone installer, which includes the required Python runtime.
- A compatible Windows x64 version of rclone. rclone establishes connections
  and handles mounts and transfers.
- WinFsp for mounting in File Explorer. rclone is sufficient for managing
  configurations and running transfers.

Install rclone and, if needed, WinFsp separately. The **Help** menu offers
**Rclone instructions** and **WinFsp instructions**. These open the official
installation guides in your browser.

## Installation

1. Run `btClone-<Version>-setup-windows-x64.exe`.
2. Choose the Setup language and, if you want one, a desktop shortcut.
3. Select **Start btClone automatically when I sign in** if you want btClone to
   start with Windows. This lets btClone automatically make selected remotes
   available as drives or folders after you sign in.
4. Finish installation and start btClone from the Start menu.

Installation applies to the current Windows user and requires no administrator
rights. The default folder is `%LOCALAPPDATA%\Programs\btClone`. For a new
installation, choose an empty folder. To update btClone, choose
**File > Exit application** and wait for the app to close. Then run the new
installer and use the same installation folder.

## First launch

1. If you have yet to select rclone or your saved selection is no longer
   usable, btClone automatically opens the **Installations** dialog. Select
   the installation you want in the list and confirm with **Use selection**.
   If your installation is missing from the list, select the existing
   executable using **Choose rclone.exe...**. If rclone is missing, install it
   separately, then choose **Search again** or specify the executable directly.
2. Once rclone is ready, btClone automatically opens the **Configuration**
   dialog if you have yet to set up a configuration file. Choose
   **Set up configuration...** and select the file you want btClone to use.
   If you closed the dialog, reopen it through **Tools > Configuration...**.
3. Once the configuration is ready, any existing entries appear on the
   **Remotes** tab. From there you can test an entry or add a remote.

### Choose a configuration

| Option | What it does |
| --- | --- |
| **Use rclone's default file** | rclone determines the location of its default file. During initial setup, you can create a new file there if one is missing. |
| **Choose an existing file...** | You specify the location of an existing file. |
| **Create a new file...** | You create a new configuration and choose its location and protection. |
| **Import a file as a private copy...** | btClone copies the existing remotes into a separate file and then uses that copy. |

A file you open directly stays in its original location. rclone saves changes
to remotes and refreshed sign-in tokens in that file. Other applications using
the same file see the changes the next time they read it. btClone reads the
file at startup and uses its current contents for new rclone operations. Choose
**Reload remotes** in the remote list's context menu or press **F5** or **Ctrl+R**
to refresh the list after external changes or to retry a failed read.

When you enable or remove configuration encryption, btClone creates a backup
and rclone updates the selected file. The same applies when you change the
optional encryption password.

On Windows, rclone may replace an external configuration file with a new file
when saving. The new file may inherit broader access permissions from its
folder than the original file had. Check the folder permissions, especially
if the configuration is unencrypted.

To switch configurations, stop any active mounts and transfers. Then choose
**Tools > Configuration... > Change file...**. Saved mount and transfer profiles
remain associated with their original configuration. If a profile is unavailable
after switching, switch back or edit the profile and select the remotes again.

When you first select an encrypted file, confirm that you want to use it.
Enter its password in the **Existing configuration password** dialog.
btClone saves it in Windows Credential Manager for your account on this
computer. Keep a separate record of the password. For example, you will need
it to use the file on another computer or under a different Windows account.
For an unencrypted file, confirm that you want to use it without a password.
Treat the file as confidential because it may contain credentials and keys.

## Main window

| Tab | Tasks |
| --- | --- |
| **Remotes** | Create, edit, test, and inspect remotes in the active configuration. |
| **Mounts** | Manage profiles, mount and unmount storage locations, and check uploads. |
| **Transfer profiles** | Edit profiles, preview changes, and start transfers. |
| **Transfer history** | Review previews and completed runs. |
| **Overview** | Check the selected rclone installation, WinFsp, and configuration status. |
| **Activity (Ctrl+L)** | Read recent messages and errors and copy them as needed. |

Open a list's context menu by right-clicking, pressing `Shift+F10`, or pressing
the Menu key. The available commands depend on the selected entry and its
current state. The menu bar contains **File**, **Tools**, and **Help**.
Under **Tools**, you will find **Installations...**, **Configuration...**,
and **Preferences...**. **Help > View user manual** opens this manual in your
default browser, including when you are offline. **Help > View changelog**
opens the release notes. Press `F1` in the main window or in **Installations...**
to open the user manual.

Use **File > New** to create a remote, a mount, or a transfer profile.

## Manage remotes

A **remote** is rclone's term for a named connection to a storage location.
For example, a remote can connect to cloud storage, an SFTP server, or an
encrypted folder.

1. Choose **File > New > Remote...** (`Ctrl+N`).
2. Enter a name and choose **Next**. If the name is already in use, btClone
   asks you to correct it.
3. Search for the name or short identifier of the provider you want to
   connect to.
4. Fill in the fields on the **Remote settings** page. Use **Change type...**
   to choose another provider while keeping the name. To see more options,
   select **Schow advanced settings**.
5. Choose **Next**, review your settings, and choose **Save remote** to start
   setup. Answer any questions from the provider and check which account you
   are using if you sign in through your browser. When setup succeeds,
   **Remote added** appears. If it fails, **Remote setup failed** shows the
   step and any recognized cause. Choose **Copy details** for a support report.
   Rclone can save settings during setup. After a failure or
   cancellation, check **Remotes** for an incomplete entry. You can edit or
   remove it there.
6. Choose **Test...** from the remote's context menu to list a directory.
   An empty directory can pass the test. If it fails, the dialog shows the
   original rclone message and any available guidance. You can review the last
   result in the remote's **Details** dialog. **Copy details** includes the test
   step, the backend, the rclone version and any useful status code.

You can select the original message and copy it from the dialog. btClone keeps
this text in memory for the current session. Logs and stored transfer history
use the existing technical fields.

You can edit, rename, or duplicate remotes, or choose **Authorize again...**
when needed. If an SFTP connection fails because its host key is unknown or
has changed, btClone can show the key for review. Choose
**Trust SSH host key...** from the remote's context menu. Check the server
and port and verify the displayed fingerprint with your server operator
through an independent, trusted channel. Save the key only after verifying
it. btClone replaces the existing host key setting for that remote. Test
the connection again afterward. SFTP uses the host key settings in rclone.
You can specify a known hosts file or pin a host key for the remote.

WebDAV requires HTTPS for servers outside your own computer. FTP sends
credentials without transport encryption unless you select TLS.

Before renaming or removing a remote, choose **Dependent remotes...** from
its context menu to check for references to its name, such as from a Crypt
remote. Those references keep the old name and may no longer resolve after
the rename or removal. btClone updates saved profiles when you rename a
remote. After removal, select the remote again in the affected profile.
**Remove...** deletes only the definition from the configuration file.
The files at the storage location are preserved.

An active mount continues to use the configuration it loaded when it was
mounted. Choose **Mount again...** to start it with the current settings.

When you edit a WebDAV remote, the protected `headers` field appears empty.
Leave it empty to keep the saved HTTP headers. To replace them, enter the
names and values separated by commas in rclone's format.

### Encrypt files with Crypt

When adding a remote, choose the Crypt provider (`crypt`) if you want rclone
to encrypt files stored through it. Choose an existing remote as the
underlying storage location and use a dedicated empty folder if possible.
Existing files stay as they are when you set up the Crypt remote. Keep
your Crypt credentials safe. You will need them to read the encrypted files
later.

Configuration file encryption protects the remote settings, passwords, and
tokens stored in the configuration file. To encrypt files on servers managed
through rclone, use a Crypt remote.

## Mount storage locations

1. Select the remote you want and choose **File > New > Mount...** (`Ctrl+M`).
   You can also choose **Add mount...** from the context menu of the mount
   list and select the remote in the profile.
2. Give the profile a name. Leave **Remote directory (empty for root)** blank
   to mount the root of the remote.
3. Under **Mount target type**, choose **Automatic drive letter** or select
   **Drive letter** and pick a free letter. To mount as a folder, choose
   **Folder (must not exist)**. In **Parent folder**, enter an existing folder
   on a local NTFS drive, or use **Choose parent folder...** to browse for it.
   In **New folder name**, accept the suggestion based on the profile name
   or enter your own. Use a name that is still available in the parent folder.
   btClone uses **Fixed disk** mode for folder mounts. When you create a
   profile, **Folder mount status** shows whether Windows blocks the folder
   target or another error has occurred. If folder mounts are blocked,
   choose **Automatic drive letter** or pick a free letter.
4. Save the profile. Select it on the **Mounts** tab and choose **Mount**
   from its context menu. Once the status shows **Mounted**, you can choose
   **Open in Explorer**.

The next time you mount the profile, File Explorer uses its name as the
drive label. Characters such as colons and slashes are replaced with spaces,
and long names are shortened. If no usable name remains, the label is
**btClone**. For network drives, File Explorer also shows the server name.

Mount settings include caching for faster access and a delay before new
uploads begin. You can choose a **VFS preset** or select **Show advanced
settings** to adjust individual cache values.

- **General purpose** is the default for new profiles and caches reads and writes.
- **Conservative** caches writes.
- **Read-only** prevents writes.
- **No cache (not recommended)** uses the rclone defaults when they turn off the VFS cache.

Presets also change cache sizes and other values. Change the advanced
settings only if you understand the possible problems and effects.

To mount a profile automatically when Windows starts, select
**Mount automatically when btClone starts with Windows**. You also need to
select **Start btClone automatically when I sign in** in btClone Setup.
If you installed btClone without this setting, exit btClone and run Setup
again with the option selected. You can use your existing installation.

Select **Automatic recovery** if you want btClone to resume a mount
automatically after an interruption. The profile's context menu offers
**Enable automatic recovery...** or **Disable automatic recovery**, depending
on the current state. For an unmounted profile, it uses the saved setting.

### Unmount and resume after an interruption

1. Save your changes and close files and programs that use the mount.
   Select the profile. Choose **Unmount...** from its context menu and confirm.
2. The mount remains active while an upload is in progress. Wait for the
   upload to finish, then try again. You can use **Cancel unmount** in the
   mount list's context menu until btClone sends the stop request.
3. If writes are pending or the status is unclear, btClone can unmount the
   profile and keep the cache and its recovery record. **Mount details** shows
   the last observed upload status. Earlier errors, such as deleting
   a file during its upload, appear in the **Failed** count and require no
   user action.

**Unmounted (resume)** indicates that a VFS cache is available. Choose
**Mount** to start rclone with the current configuration and this cache.
The same applies when you mount the profile again or have enabled automatic
mounting at sign-in. rclone can resume pending uploads and overwrite newer
files. If you have changed the remote's storage location, pending uploads
may go to the new location.

**Force stop...** is a separate action. Confirm only if you accept the
possible loss of changes that have yet to be uploaded. btClone keeps the
cache for recovery.

### Delete the cache of an unmounted profile

To start with an empty cache, select the unmounted profile and choose
**Delete cache...** from its context menu. Confirming permanently deletes
the profile's known local cache files and any unuploaded changes they contain.
After successful cleanup, btClone removes the recovery record. Choose
**Mount** from the context menu to start the same profile with its saved
settings and an empty cache.

To remove an unmounted profile that has a recovery record, choose
**Resolve problem...** in its context menu, then **Force remove profile...**
in the dialog. Both commands preserve cloud data. If cleanup is interrupted
or a cache file is locked, close any programs using the cache and repeat the
same command. Once cleanup begins, resuming pending writes is blocked.

### Check an active mount

btClone checks active mounts in the background. If a problem occurs, choose
**Resolve problem...** from the profile's context menu and select
**Check status** in the dialog to refresh the status. If the check runs into
a problem or an rclone lock, btClone retries automatically. If repeated
attempts fail, **Recheck and reset attempts** checks the running process
immediately, even after all automatic attempts have been used. The process
keeps running. Automatic recovery pauses for this mount. To turn it back on,
choose **Enable automatic recovery...** in the profile's context menu.

When rclone confirms a retry, the **Status** column shows
**Waiting to retry upload** or **Retrying upload**. Previous failures remain
visible under **Write-back**.

With the VFS cache off, **Write-back** counts direct uploads under
**Uploading**. **Queued** stays at zero.

The **Upload progress** column shows how far uploads have progressed. The
percentage is based on the total size of queued, active, and completed uploads
in the current batch. It can fall when new files are added. Once all uploads
have finished, the column shows **None**. The current combined speed of active
uploads appears next to the percentage when it can be measured. The speed
can also appear when the percentage is **Unknown**, for example during a
streaming upload with an unknown file size.

**VFS queue and capabilities...** in the mount profile's context menu shows
individual queued files when the list is available. Otherwise, see
**Mount details...** for the totals. Use **Refresh root directory** to read
the root directory again. Use **Forget directory metadata...** to reload the
cached directory listings. First close any programs using the mount. btClone
checks that writes have completed and keeps cached file contents.

After a mount problem, open **Mount details...** for the observed step and
any cause reported by rclone. **Copy details** copies the diagnostic fields
without including the mountpoint or cache path.

## Transfer files

For a one-time copy, move or one-way sync, choose **File > New > Temporary
transfer...** (`Ctrl+Shift+T`). Enter the settings and choose **OK** to open the
preview. Review the changes and choose **Start this transfer**. The
**Temporary transfer** area below the tabs shows a progress bar during the run.
The measurements list shows live progress and the result in the **Field** and
**Value** columns.
Press `Alt+M` to focus the measurements list. Use the arrow keys to read each
row. The focused row updates live. Press `Tab` to reach the available actions.
Use **Cancel transfer** to request cancellation or **Run details...** to open
the details of that run. Once the run ends, choose **Hide area** to close the
area. The run stays in **Transfer history** without creating a profile.
Use a transfer profile for Bisync.

Choose **File > New > Transfer profile...** (`Ctrl+T`). On the
**Transfer profiles** tab, **Add transfer...** is available in the list's
context menu even when the list is empty. Open the menu by right-clicking
or pressing `Shift+F10` or the Menu key. Choose the transfer type. For each
side, choose a local folder or a remote. For a remote, specify the directory
relative to its root, for example `Invoices/2026`. Leave the directory field
empty to use the root. rclone transfers the contents of the source folder
directly into the destination folder. If `Invoices/2026` contains
`Statement.pdf` and the destination is `Archive`, the file goes to
`Archive/Statement.pdf`.

Below the profile list, a progress bar shows the name and progress of the
running profile. Both transfer bars animate without a percentage while rclone
has no usable byte total.

| Type | Effect |
| --- | --- |
| **Copy** | Transfers missing and changed files. Files with the same name at the destination may be overwritten. Extra destination files are kept. |
| **Move (remove source files)** | Transfers files and removes them from the source after a successful transfer. Source files that are already identical at the destination are also removed. |
| **One-way sync (delete destination-only files)** | Makes the destination match the source. Files that exist only at the destination may be deleted. |
| **Bisync (bidirectional synchronization)** | Synchronizes changes in both directions. Changes and deletions can carry over to the other side. |

Under **Show advanced settings**, you can include or exclude files using
filters and specify a backup directory for previous file versions. For Copy,
Move, and One-way sync, the backup directory must be on the same file system
as the destination, for example on the same remote. It must be separate from
the source and destination directories. For Bisync, you can specify a
separate backup directory on each side's file system. The backup directories
must also be separate from each other. Leave the corresponding directory field
empty to turn off version backups for that side.

With **One-way sync**, you can limit how many files may be deleted at the
destination. `0` blocks deletions, and `-1` allows deletions without a
limit. Bisync has its own percentage-based deletion limit for each side.
An empty field uses the default of the selected rclone version.

### Run or preview a transfer

Select the saved profile and choose **Run now** from its context menu.
The run uses the current configuration. To preview the transfer, follow
these steps.

1. Save and select the profile. Choose **Review and start...** from its
   context menu.
2. In **Summary**, check the folders and the transfer type. For Copy, Move,
   and One-way sync, **Planned changes** shows which files are expected to
   be created, overwritten, or removed. Press `Ctrl+F` to search by name
   or path. For Bisync, the **Dry-run report** is available in **Summary**
   and on a separate tab. Review both sides.
3. Choose **Start this transfer** if the preview matches your expectations.
   Mounts and transfers can run at the same time. Open files and pending
   uploads can affect the transfer.
4. In **Transfer history**, select the run and open **Run details...** to
   review the result and messages.

btClone keeps the latest 200 preview and transfer entries, including failures.
Use **Older runs** to browse older entries and **Newest runs** to return to
the latest ones. Older entries are removed automatically. The most recent
entry for each saved profile is kept.

The preview shows the changes expected before the actual transfer. If it is
more than five minutes old when you choose **Start this transfer**, btClone
warns that the preview may no longer be accurate. Choose **Refresh preview**
to run a new dry-run, **Run transfer anyway** to proceed, or **Cancel transfer**
to close the preview. When the transfer starts, rclone uses the current
configuration and compares both sides again. If you edit one of the remotes
involved after previewing, refresh the preview. Avoid making other changes
to the folders during the preview and transfer. If you cancel a running
transfer, changes already made remain in place.

### Set up and recover Bisync

For the first run, select the saved Bisync profile and choose
**Initialize / resync Bisync...** from its context menu. Specify which file
version rclone should prefer when versions differ. In the Bisync settings
and report, **Path1** is the source and **Path2** is the destination. During
resync, rclone merges the two folders and establishes a comparison baseline.
It can overwrite files and bring back files previously deleted from one side.
Back up important data on both sides first and read the **Dry-run report**
before confirming. In a Bisync dry run, rclone may omit changes or leave the
affected side unclear. A copy skipped during the dry run may also show up as
an apparent deletion in the report. Check the paths on both sides before
starting. btClone inherits these dry-run limitations from rclone.

After initialization succeeds, choose **Run now** for regular runs or
**Review and start...** for a preview. btClone keeps the baseline for each
profile. Changing folders or filters requires a new baseline. After an
interruption, read **Run details...** and check both sides before deciding
how to recover. Always start a resync manually.

If you select **Check access using the test file on both sides**, create a
file named `RCLONE_TEST` at the same relative path in both folders before
the first dry run. If you specified a different test file name, use it.
Make sure your filters allow the test file on both sides.

## Set up schedules

Select a saved profile and choose **Schedule...** from its context menu.
Select **Enable this schedule**, choose a trigger, and save with **OK**.

| Trigger | When it runs |
| --- | --- |
| **Interval** | Repeats after the specified number of minutes. |
| **Daily at a local time** | At the specified time (`HH:MM`) in the local Windows time zone. |
| **Windows login** | When btClone starts at Windows sign-in. Select **Start btClone automatically when I sign in** in Setup. |
| **After a successful transfer** | When another selected profile completes an actual transfer successfully. |

With **Run transfers automatically without confirmation** selected, btClone
runs the saved profile directly with the current configuration when the schedule
is due. Changing a remote's storage location can affect the next run. The
schedule stays enabled after such a change. The transfer can overwrite, move,
or delete files. Bisync can change both sides. Initialize Bisync before the
first scheduled run. With automatic execution off, btClone runs a preview.
See **Transfer history** for the report.

1. **Save the profile.** When you save changes to a transfer profile, btClone
   pauses its active schedule.
2. **Re-enable the schedule.** Open **Schedule...** from the saved profile's
   context menu. Review the settings on the **Profile** tab. On **Settings**,
   select **Enable this schedule** and confirm with **OK**. To start transfers
   without confirmation, also select
   **Run transfers automatically without confirmation** before confirming.

btClone must keep running in the background for schedules to work. You can
leave it hidden in the notification area. A due schedule waits while a transfer
is running. Multiple missed times on a daily or recurring schedule may be
combined into a single run. Errors can pause a schedule, for example if a
required remote is missing or the file cannot be unlocked. Check the history
on the **History** tab of the **Transfer schedule** dialog and open
**Run details...** in **Transfer history**. Failed previews and transfers show
any recognized cause. Use **Copy details** in the failure dialog or run
details to copy the diagnosis for a support report.
Resolve the issue, then enable and save the schedule again.

## Preferences

Open **Tools > Preferences...** (`Ctrl+,`).

- On **General**, set the interface language, size display unit, and close
  behavior. Under **Notifications for mounts and transfers**, choose when
  btClone notifies you. **Errors only** includes Windows notifications for
  mount problems. **Completion and errors** also notifies you when a mount
  is ready or has been safely unmounted.
  **Quiet — status and history only** turns off notifications.
- On **Design**, choose a light or dark appearance or follow the Windows
  setting.
- On **Mounts**, enter the absolute path of an existing folder in
  **Default parent folder** or use **Choose parent folder...**. After you save,
  btClone suggests this folder for new profiles when you choose a folder target.
  You can change the suggestion in the profile. Clear the setting to leave the
  parent folder field blank in new profiles. Existing profiles keep their
  saved targets.
- On **Keyboard**, change or record the global shortcut to show or hide
  btClone's main window. The default is `Ctrl+Alt+Shift+C`.

**Apply** saves your preferences and leaves the dialog open. **OK** saves and
closes the dialog. To apply a new interface language or appearance, exit
and reopen btClone.

## Notification area and exit

Choose **File > Hide to notification area** to hide the main window. If
**Close window to notification area** is enabled, closing the window also
hides it, for example when you press `Alt+F4`. Active mounts and schedules
keep running. Use the btClone icon in the notification area or the global
shortcut to reopen the main window.

**File > Exit application** (`Ctrl+Q`) exits btClone completely. If a
transfer is running, btClone asks whether to cancel it. Choose **Yes** to
cancel the transfer and continue exiting once it stops, or **No** to keep
btClone open and let the transfer continue.
If mounts are active, btClone asks for confirmation before unmounting and
exiting. If safe unmounting is blocked, btClone stays open so you can check
the upload or file status.

When Windows shuts down, restarts, or signs you out, btClone pauses new
transfers and tries to unmount active mounts automatically.
btClone unmounts drives without asking even when it cannot tell whether files
are still open for writing. **With the VFS cache off or in Minimal mode, you
may lose unsaved changes.** Save your changes and close open files before
shutting down. A detected active upload blocks unmounting. When unmounting
manually, confirm that the files are closed.

When Windows says btClone is unmounting its drives, wait up to 30 seconds.
If btClone asks you to cancel shutdown, choose **Cancel**.

If a transfer is running, the **Windows shutdown paused** dialog asks whether
to cancel it when you return to the desktop. Choose **Yes** to cancel the
transfer or **No** to let it continue. Start Windows shutdown again once the
transfer has stopped.

During shutdown, you can read an open transfer preview. After you cancel
Windows shutdown and choose to keep the preview open, you can refresh it or
explicitly start the transfer.

If a mount is blocked, save your changes, close the files and programs
using the mount, and wait for uploads to finish. Choose
**Retry safe unmount** or use the **Mounts** tab. If btClone unmounts the
profiles in the background, the status tells you when to start shutdown again.
For writable mounts with a VFS cache, automatic unmounting keeps the recovery
record if you have yet to confirm that files are closed. Forcing shutdown
can interrupt transfers and uploads.

## Data, backups, and uninstalling

By default, btClone stores settings, profiles, and history under
`%LOCALAPPDATA%\btClone`. Configurations managed privately by btClone may be
under `%APPDATA%\btClone`. Find the path of the active rclone file in
**Tools > Configuration...**.

In the backup dialog, available under **Tools > Configuration... > Backups...**,
you can back up the active rclone configuration, export a copy, or restore a
backup of that configuration. To keep a copy before changing remotes, choose
**Create backup**. Before changing the file's protection or restoring a backup
over a working configuration, btClone backs up the active file with its
existing protection.

An older encrypted backup may require an older password. Restoring a backup
returns the remote definitions and credentials to their saved state. Check
the displayed path and backup date before confirming.

Use **Tools > Configuration... > Encryption...** to change how the
configuration file is protected. First close all files on mounted drives and
finish any active transfers. btClone must be able to unmount active mounts
safely before changing protection.

### Uninstall btClone

1. Check that all uploads have finished. Exit btClone through
   **File > Exit application** and wait for it to close.
2. Uninstall btClone. This also removes the startup shortcut created by Setup.

By default, uninstalling keeps your user data. Optional cleanup removes
settings, profiles, registered configurations in btClone's AppData folders,
backups, saved configuration passwords, and caches owned by btClone. Any
pending writes in those caches are lost. Configurations stored outside those
folders, rclone, WinFsp, and files at your storage locations are preserved.

## Accessibility and keyboard controls

btClone uses native Windows menus, lists, and dialogs. Press `Tab` and
`Shift+Tab` to move between controls. When the tab bar has focus, use
`Left Arrow` and `Right Arrow` to switch tabs. Then press `Tab` to move to
the selected tab's controls. In lists, press `Enter` to open details for the
selected entry. You can use the keyboard to select and copy messages in
details dialogs and in **Activity (Ctrl+L)**.

| Key | Action |
| --- | --- |
| `Shift+F10` or the Menu key | Opens the context menu. |
| `Ctrl+N` | Adds a remote. |
| `Ctrl+E` | Edits the selected remote, mount, or transfer profile when **Edit** is available. For a mount or transfer profile, focus its list. |
| `F2` | Renames the selected remote. |
| `Ctrl+M` | Adds a mount. |
| `Ctrl+T` | Creates a transfer profile. |
| `Ctrl+Shift+T` | Opens the settings for a temporary transfer. |
| `F5` or `Ctrl+R` | Reloads the configuration in **Remotes** and in the **Configuration** dialog. In **Installations**, it runs **Search again**. |
| `Delete` | Removes the selected entry after confirmation if the action is available. |
| `Ctrl+L` | Opens **Activity (Ctrl+L)**. |
| `Ctrl+,` | Opens **Preferences**. |
| `F1` | Opens the user manual in the default browser. |
| `Alt+F4` | Closes the main window or hides it in the notification area, depending on your preferences. |
| `Ctrl+Q` | Exits btClone completely. |

## Troubleshooting

### rclone cannot be found

Open **Tools > Installations...** and choose **Search again**, or use
**Choose rclone.exe...** to specify the path. If you moved or replaced
rclone, check the displayed version and confirm the correct selection.
See **Installation details...** on the **Overview** tab.

### The configuration is locked, missing, or has changed

Open **Tools > Configuration...** and compare the displayed path with the
location of your file. The dialog offers an action for the current state.

- **Save existing password...** checks the existing password and saves it again
  if btClone can open the file with it.
- **Review changed file...** lets you check a changed default path, for example,
  and explicitly accept the file. To refresh the remotes in the same file,
  choose **Reload**.
- **Restore from backup...** offers recovery for a missing or damaged file.
  Check the displayed path and available backups before continuing.

If a password change was interrupted, enter the password that currently opens
the file. To use a completed file from an interrupted creation or import,
select it as an existing configuration.

To review temporary configuration files that remain, open **Work files...**
in the **Configuration** dialog. Use **Next page** to browse and **Refresh**
to return to the first page. **Show only removable files** filters the list.
A page can be empty even when **Next page** is available.

Select unused entries on the current page and choose **Remove selected files...**
above the list. The selection details explain when removal is unavailable.
After confirmation, btClone checks each entry again, shows the results, and
returns to the first page with the current filter.

Recognized work files with missing or outdated receipts and empty work
folders can be removed after an additional warning in the confirmation dialog.
The action is unavailable for active files, recovery data, and folders with
unexpected contents.

### A drive cannot be mounted or unmounted

Check that WinFsp is available, the drive letter is free, and the remote
passes its test. Run btClone with standard user permissions so the mount is
available in the same session as File Explorer. If unmounting is blocked,
open **Mount details...** and check whether an upload is in progress.
Save and close files and programs using the mount before retrying. If disk
space is low, free space outside the affected cache. Keep the cache if you
want to recover changes that have yet to be uploaded. After recovery, check
the affected files at the storage location.

### A preview or transfer fails

Select the entry in **Transfer history** and open **Run details...** by
pressing `Enter` or choosing it from the entry's context menu. Check the
reported paths, permissions, filters, and deletion limits. If the transfer
itself failed, some changes may already have been made. Resolve the issue.
Use **Review and start...** if you want a fresh preview before retrying.

### The main window is hidden

Check the Windows notification area, including the hidden icons if needed.
Use the btClone icon or the global shortcut. If the shortcut is already in
use, open btClone again from the Start menu. In the reopened window, choose
a different combination under **Tools > Preferences... > Keyboard**.
