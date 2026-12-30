# btClone – User manual

btClone is a Windows application that makes **rclone** easier to use.
It provides access to cloud storage and servers. The application can mount
their directories as drives or folders in Windows File Explorer. You can
then open the files stored there in your usual Windows applications and
edit them if you have write permission.

btClone can also copy, move, or sync files. Both the source and the
destination can be local folders or directories in cloud storage or on a
server. Synchronization reconciles the files in one direction or both.
Transfers can run on demand or on a schedule. For example, you can copy
the files in a local project folder to an archive folder in cloud storage
every evening.

A **remote** contains the settings for connecting to a storage location.
You can use the same remote in several profiles. A **mount profile**
specifies which directory appears in File Explorer and under which drive
letter or folder path. A **transfer profile** records the source,
destination, and transfer type so you can run the same task again. For
one-off tasks, btClone offers a **temporary transfer** without a saved
profile.

You set up and manage these tasks in btClone. In the background, the
separately installed **rclone** program accesses the services and performs
the file operations. The available cloud storage and server services depend
on the version of rclone you use. Mounting in Windows File Explorer also
requires **WinFsp**.

## Contents

[TOC]

## Installation and first launch

You need Windows 11 (x64) and a compatible Windows x64 version of rclone.
Mounting in File Explorer also requires WinFsp. Install and update rclone
and WinFsp separately. The **Rclone instructions** and **WinFsp instructions**
entries in the **Help** menu link to their respective installation guides.

1. To install btClone, run `btClone-<Version>-setup-windows-x64.exe`.
   btClone is installed for the current Windows account. The required
   runtime is included. Installation requires no administrator rights.
2. To start mounts or schedules at Windows sign-in, select **Start btClone
   automatically when I sign in** in Setup. Set up the individual tasks in
   btClone afterward.
3. If the **Installations** dialog appears when btClone starts, select the
   rclone installation you want and confirm with **Use selection**. If it
   is missing from the list, use **Choose rclone.exe...** to specify the
   executable. After installing rclone separately, choose **Search again**
   to refresh the list.
4. In the **Configuration** dialog, use **Set up configuration...** to
   choose the rclone configuration file. Once the file is set up, any
   existing entries appear on the **Remotes** tab. You can reopen the
   dialog through **Tools > Configuration...**.

A new installation requires an empty installation folder. Setup suggests
`%LOCALAPPDATA%\Programs\btClone`. To update, first close btClone with
**File > Exit application**. Then run the new installer and use the same
folder.

The **Overview** tab shows the status of rclone, WinFsp, and the
configuration. **Help > View user manual** (`F1`) opens the manual in your
default browser, including when you are offline.
**Help > About** shows the btClone version, developer, copyright, and license.

## Manage the configuration

### Select and switch files

The rclone configuration file contains the remotes and can contain
credentials, sign-in tokens, and Crypt keys. **Tools > Configuration...**
opens a dialog that shows the active path and how the file is protected.

| Option | Use |
| --- | --- |
| **Use rclone's default file** | rclone determines the default path. If the file is missing during setup, you can create a new one there. |
| **Choose an existing file...** | btClone uses the file in its current location. |
| **Create a new file...** | You can choose the location and protection when you create the configuration. |
| **Import a file as a private copy...** | btClone copies the remotes into a separate configuration file and then uses that copy. |

You can use an existing file directly in btClone, rclone, and other
applications. rclone writes changes and refreshed sign-in tokens to the
shared file. btClone reads it at startup and for new operations. After
external changes, use **Reload** in the **Configuration** dialog or
press `F5` on the **Remotes** tab to refresh the display.

When rclone replaces a file while saving, the new file can inherit the
folder's access permissions. Check these permissions, especially if the
configuration is unencrypted.

Use **Change file...** to select another file once active mounts and
transfers have stopped. Saved mount and transfer profiles remain
associated with their original configuration. They are available again
when you switch back to that configuration. If you want to use a profile
with different remotes, edit the profile and select those remotes.

### Password, encryption, and backups

When you first adopt an encrypted file, you need its existing
**configuration password**. btClone verifies it and saves it in Windows
Credential Manager for the current Windows account. Keep a separate
record of the password, for example to use the file under another Windows
account or on another computer. You can use unencrypted files without a
password.

In the **Configuration** dialog, **Encryption...** opens the options
for protecting the file. You can encrypt the file, change the password,
or remove encryption. To let btClone unmount active mounts safely, first
close any files open on those mounts and finish running transfers.
btClone backs up the configuration with its existing protection.
Existing copies and backups also keep their current protection.
Configuration encryption protects the connection data in the file.
To protect the files at the storage location, you can use a
[Crypt remote](#encrypt-files-with-crypt).

**Backups...** in the **Configuration** dialog opens backup management.
You can back up the active configuration, export a copy, or restore it
from a backup. The export contains the rclone configuration with its
current file protection. btClone manages mount and transfer profiles and
schedules separately. When restoring a backup, btClone returns the
remote definitions and credentials to the state saved in the backup.
Check the backup date and path before confirming. btClone backs up a
file that still works before replacing it. An older encrypted backup may
require the password that was in use at the time.

## Set up and manage remotes

The rclone documentation calls a connection to a storage location a
*remote*.

1. Choose **File > New > Remote...** (`Ctrl+N`) to open the wizard.
   Enter a unique name and choose **Next** to select a provider or
   connection type.
2. Search for providers and connection types by name or rclone identifier.
   The wizard displays the fields for your selection. Select **Schow
   advanced settings** to display additional options. The provider's
   original help may appear in English.
3. Once the settings are complete, choose **Next** to start setup.
   Depending on the service, the provider may ask questions or open a
   sign-in page in your browser. Check the selected account before
   confirming sign-in. Because rclone can write the definition during
   setup, an entry may already appear on the **Remotes** tab after a
   failure or cancellation. You can edit or remove it there.
4. Choose **Test...** from the context menu to check whether btClone can
   list a directory. An empty directory can pass the test. **Details...**
   shows the last result and the stored values that are visible in the editor.

**Edit...** (`Ctrl+E`) opens the remote's settings. Depending on the
remote, you can renew authorization through **Authorize again...** in the
context menu. Mounts pick up changed remote settings the next time they
start. For an active mount, use **Mount again...** in its context menu.

Before renaming or removing a remote, choose **Dependent remotes...** from
the context menu to see which other remotes refer to its current name.
Update those references afterward, for example in a Crypt remote built on
top of it. Saved profiles follow a rename in btClone. If you remove a
remote, affected profiles need another one. **Remove...** deletes the
remote definition from the configuration file. The files at the storage
location remain in place.

### Notes on SFTP, WebDAV, and FTP

- **SFTP** – If the test reports an unknown or changed host key, choose
  **Trust SSH host key...** in the context menu to show its fingerprint.
  Before saving, use an independent, trusted channel to check the server,
  port, and fingerprint against the information from the server operator.
  Saving replaces the remote's current host key setting. Run the test
  again to check the remote with the new setting.
- **WebDAV** – Servers outside your own computer require an HTTPS
  address. If you leave the protected `headers` field blank when editing,
  btClone keeps the saved HTTP headers.
- **FTP** – If the server supports TLS, you can enable encryption in the
  remote settings. Without TLS, FTP sends credentials unencrypted along
  with the rest of the traffic.

### Choose a directory on a remote

When setting up a mount or transfer, you can enter the path directly
or use the button next to the path field to choose a directory. This
also works for folders where you keep earlier file versions. You can
browse the remote without mounting it in File Explorer.

For example, to transfer files to `Invoices/2026` in cloud storage,
choose the destination remote and use the **Choose destination folder...**
button. If the field already contains a path, btClone opens that directory.
Otherwise, it starts at the root of the remote.

If btClone cannot open the path you entered, it stays in the **Current
directory** field. Correct the path and press Enter again. The list still
shows the subdirectories of the last directory you opened. While the path
differs from that directory, you cannot select or create a folder.

In the **Directories** list, press Enter to open the selected folder.
In this example, open **Invoices** and then **2026**. The **Select current
directory** button (`Ctrl+Enter`) uses the open folder. You can select it
even if the list is empty. The list shows only directories, so the
folder may still contain files.

To use a highlighted folder without opening it, choose **Select this
directory** from the list's context menu. Press Escape to leave the
original path field unchanged.

| Shortcut | Action |
| --- | --- |
| Backspace in the list or `Alt+Up` | Open the parent directory. The folder you just left is selected again. |
| `Alt+Left` or `Alt+Right` | Go back or forward through the directories you have visited. |
| `Ctrl+Home` | Go to the root directory. |
| `Alt+D` | Move to the **Current directory** field. Press Enter to open the path you entered. |
| `Alt+I` | Move to the **Directories** list. |
| `Alt+F` or `Ctrl+F` | Filter the list by part of a folder name. Press Enter to return to the list. |
| `Alt+E` or `F5` | Read the directory from the remote again. |

When you go back, btClone may show a list that is up to a minute old.
If you recently created a folder on another device, for example, use
the **Refresh** button to update the list. If the directory takes too long to load,
use the **Stop loading** button.

If btClone detects a change to the selected remote or an underlying
remote, it displays a message and closes the picker. The original path
stays in the field. This can also happen when the provider refreshes your
credentials. Press `F5` on the **Remotes** tab to reload the connections,
then open the picker again.

If the storage provider supports empty folders, the **New folder...**
button (`Ctrl+Shift+N`) lets you create a folder in the open directory.
The new folder is then selected in the list. **The folder stays on the
remote** even if you cancel the directory selection or the profile editor.

### Encrypt files with Crypt

A **Crypt** remote needs an underlying storage location, preferably a
dedicated empty folder. After selecting the underlying remote, use the
**Choose underlying folder...** button to select the folder.
rclone encrypts files when writing through the
Crypt remote. Files already in the folder keep their existing format.
You can read the encrypted files through the Crypt remote. To do so,
you need its password and the second password if you set one. Keep both
in a safe place.

## Mount storage locations in File Explorer

### Create and mount a profile

1. Choose **File > New > Mount...** (`Ctrl+M`) to name the profile and
   select the remote. Use the **Choose remote folder...** button to
   [choose a directory](#choose-a-directory-on-a-remote).
   Leave **Remote directory (empty for root)** blank
   to mount the root of the remote.
2. The profile also determines where the mount appears in Windows. You
   can select a free **Drive letter** or have one assigned automatically.
   Drive mounts can use **Fixed disk** or **Network drive** mode. A **folder
   target** needs an existing parent folder on a local NTFS drive and a name
   for the new folder. If Windows blocks the folder target, choose a drive
   letter.
3. The saved profile appears on the **Mounts** tab. Select the profile and
   choose **Mount** from its context menu. Once the status shows
   **Mounted**, use **Open in Explorer** to open the storage location.

You can change an unmounted profile with **Edit...** in its context menu
(`Ctrl+E` in the mount list) when the action is available.

If btClone cannot save the profile, the dialog stays open with all your
entries intact. After closing the error message, you can correct the
settings and choose **OK** to try again. **Cancel** discards your unsaved
changes.

Select **Mount automatically when btClone starts with Windows** to
mount the profile at Windows sign-in. Automatic startup must also be
enabled in Setup. You can enable it later by running Setup again.

To use an existing profile as a starting point, choose **Duplicate...**
from its context menu (`Ctrl+D`). You can do this even while the mount is
running. The suggested profile name is already selected. You can change
any of the settings before choosing **OK** to save the copy.

The copy keeps the Windows sign-in and automatic recovery settings.
If you selected **Automatic drive letter**, the copy also gets a free
letter when mounted. If you chose a specific letter, btClone suggests
another free one when possible. For a folder mount, btClone keeps the
parent folder and suggests a new folder name. If you change the parent
folder, btClone adds a number to the suggested name if another profile
already uses that name there. If you entered your own folder name,
btClone keeps it. Each mount has its own cache.

### Understand the cache and uploads

The VFS cache stores mount data locally. Writes can still be pending in
the cache even when a file is already visible in File Explorer.
**General purpose** is the default for new profiles. It lets rclone
cache reads and writes. **Conservative** caches writes, while
**Read-only** prevents them. **No cache (not recommended)** is available
when the rclone defaults turn off the cache. Saved profiles keep their
existing settings.

In the advanced settings, you can choose a cache folder and a maximum
size, among other options. Selecting a preset also resets the other
cache settings to the preset's values. Open files and pending uploads
can temporarily exceed the configured size. Make sure the cache location
has enough free space.

- The **Write-back** column shows pending, active, and failed uploads.
  Earlier failures may remain visible after a successful retry.
- **Upload progress** takes into account the size of uploads that are
  waiting, in progress, or completed during the current batch. The
  percentage can fall when more files are added. If reliable sizes are
  unavailable, the percentage can be unknown even when an upload speed
  is shown.
- **Mount details** shows the last observed status. **VFS queue and
  capabilities...** shows individual queued files if rclone provides
  the queue.

If files have changed at the storage location and are still missing
in File Explorer, use **Refresh root directory** to read the root
directory again. **Forget directory metadata...** in the context menu
clears cached directory listings. First close programs that use the
mount and wait for writes to finish. Cached file contents are kept.

### Unmount and recover

1. Before unmounting, save all changes and close files and programs that
   use the mount. Then choose **Unmount...** from the context menu to
   open a confirmation prompt.
2. If an upload is still in progress, wait for it to finish before
   trying to unmount again. **Mount details** shows the status.
   **Cancel unmount** is available until btClone sends the stop request.
3. After safely unmounting a writable mount with a VFS cache, btClone
   checks the cache for writes that may have arrived during unmount.
   If writes are pending or the check is inconclusive, btClone keeps
   the cache available for recovery and shows **Unmounted (resume)**.

**Mount** and **Mount again...** use the existing cache and the current
configuration. This also applies to mounts at sign-in. rclone can
resume pending uploads and overwrite newer files. If the remote's
storage location has changed, these uploads may go to the new
destination. Check the destination before resuming an interrupted
mount.

If **Automatic recovery** is selected in the profile, btClone can
restart an interrupted mount. When a problem occurs, choose
**Resolve problem...** from the context menu to open a dialog with
more actions. **Check status** retrieves the current status. For a
process that is still running, **Recheck and reset attempts** starts
a new check. Automatic recovery pauses for this mount. Use
**Enable automatic recovery...** in the context menu to turn it
back on if needed.

If rclone fails to return a usable response to a status check on a running
mount, btClone shows the problem immediately in the mount status and on
the **Activity** tab.
A Windows notification can appear only if another check still fails at
least ten seconds later. Brief interruptions do not use up automatic
recovery attempts.

**Force stop...** stops rclone for the selected mount. Changes to open
files that have yet to be uploaded can be lost even if the cache is
kept. Use this command only if you can accept the possible data loss.

**Delete cache...** in the context menu of an unmounted profile
removes its known local cache files, including changes that have yet
to be uploaded. For a profile with a recovery record, you can also
open **Resolve problem...** and choose **Force remove profile...**.
This removes the profile as well. Both actions preserve the files at
the storage location. If cleanup is interrupted, close programs that
use the cache and try again. Once cleanup begins, resuming is blocked.

## Transfer files

### Choose the source, destination, and transfer type

For recurring tasks, choose **File > New > Transfer profile...**
(`Ctrl+T`). For one-off tasks, use
[temporary transfers](#temporary-transfers).

The source and destination can each be a local folder or a directory
on a remote. The **Choose source folder...** and **Choose destination
folder...** buttons open the Windows folder picker or let you
[choose a directory on a remote](#choose-a-directory-on-a-remote),
depending on the location. Specify remote directories relative to the root, for
example `Invoices/2026`. Leave the field blank to use the root.
rclone transfers the **contents** of the source folder. If
`Invoices/2026` contains `Statement.pdf` and the destination is
`Archive`, the file goes to `Archive/Statement.pdf`.

| Transfer type | Effect |
| --- | --- |
| **Copy** | Transfers missing and changed files. Destination files with the same name can be overwritten. Extra files at the destination are kept. |
| **Move** | Removes source files after successful transfer. It also removes source files that are already identical at the destination. |
| **One-way sync** | Makes the destination match the source. Files that exist only at the destination can be deleted. |
| **Bisync** | Reconciles changes in both directions. Deleting a file on one side can also affect the other side. |

Select **Show advanced settings** to display the include and exclude
pattern fields, among other options. Patterns use rclone syntax.
Enter one pattern per line. Exclusions take precedence. When include
patterns are set, rclone considers only files that match an include
pattern and are not excluded.

In the advanced settings, you can also set bandwidth and the number
of simultaneous transfers and checks. For Copy, Move, and One-way
sync, you can compare files by checksum. If the source and destination
do not support a common checksum type, rclone compares file sizes
when this option is enabled.

You can specify a separate backup folder for earlier versions of
files. For Copy, Move, and One-way sync, it must be on the destination
filesystem. With Bisync, each side has its own backup folder on its
respective filesystem. Backup folders must be separate from the
source, the destination, and each other. Leave the backup directory
blank to turn off version backups for that side. When you select the
root of a remote as the backup directory, the field shows `/`.

For One-way sync, you can limit the number of deletions at the
destination. `0` blocks deletions and `-1` removes the limit.
Bisync uses a separate percentage limit for deletions on each side.
Leave the field blank to use the default of the selected rclone
version.

On the **Transfer profiles** tab, choose **Edit...** (`Ctrl+E`) from the
selected profile's context menu to change its settings. To make a copy,
choose **Duplicate...** (`Ctrl+D`) from the same menu.

You can change the suggested name, folders, and other settings for the
copy in the dialog. For example, you can reuse the same filters for a
different source folder. The **OK** button saves the copy without starting
a transfer. The original profile stays unchanged.

If the original profile uses an rclone default for a limit, the copy keeps
using that default. For example, changing the destination folder leaves
the number of concurrent file transfers up to rclone. Changing the number
itself sets a fixed value for the copy.

If the profile has a schedule, the copy keeps its settings with the
schedule disabled. Choose **Schedule...** from the context menu to
review and enable it. The copy has its own transfer history. Initialize
a copied Bisync profile separately before its first regular run.

### Preview, run, and review the result

Select a saved profile on the **Transfer profiles** tab. Choose
**Run directly** from the context menu or press `Ctrl+Enter` to start the
transfer without further confirmation. If no slot is free or the profile
conflicts with a running transfer, you can choose **Add to queue** or
press `Shift+Enter` to queue the job.

To check the expected changes first, choose **Show preview...** from the
context menu or press `Ctrl+Shift+Enter`. The dry run transfers no files.

1. The **Summary** tab shows the selected folders and transfer type.
   Before starting, check that the run is set up as intended.
2. The **Planned changes** tab shows which files are expected to be
   created, overwritten, or removed. Press `Ctrl+F` to search by
   filename or path. For Bisync, use the **Dry-run report** tab.
   Check both directories when reviewing the preview.
3. Choose **Refresh preview** to repeat the dry run. This is useful if
   files or remotes have changed. If the preview is more than five minutes
   old, btClone offers to refresh it before you start or queue the job.
4. Choose **Run directly** to start the transfer immediately or **Add to
   queue** to queue the job. **Cancel** closes the preview without creating
   a job.

Transfers can run while mounts are active. Avoid changing the same
files in parallel, especially if uploads from a mount are still
pending. Mount caches and parent folders containing them cannot be
used as local transfer directories.

The **Transfer profiles** tab shows progress for saved profiles.
When the total size is unknown, the progress bar shows no percentage.
Choose **Cancel transfer** from the context menu. btClone asks whether
you want to cancel the displayed transfer. **No** is selected by default.
Choose **Yes** to request cancellation. Any changes already
made to files remain in effect. Check the files at the source and
destination before starting again.

On the **Transfer history** tab, choose **Run details...** to view
information about the selected entry. Failed runs also appear there.
btClone keeps the 200 newest entries plus the last entry for each saved
profile. Use **Older runs** to view earlier entries and **Newest runs**
to return to the first page.

### Temporary transfers

Choose **File > New > Temporary transfer...** (`Ctrl+Shift+T`) to open
the settings for a one-off run. You can select the source, destination,
and transfer type (**Copy**, **Move**, or **One-way sync**). Advanced
settings such as filters and bandwidth limits are also available.
Bisync requires a saved transfer profile.

By default, **OK** starts a dry run. In the preview, you can review **Summary**
and **Planned changes**. **Refresh preview** repeats the dry run with
the same settings. Choose **Run directly** to run it immediately
or **Add to queue** to authorize automatic execution when its turn comes.

After you start the transfer, a dedicated **Temporary transfer** area
appears separately from the tabs and their controls. It displays the
preparation stage and remains visible when you switch tabs. During the
run, the progress bar shows the proportion of data transferred once
rclone reports a usable total size. Until then, the bar moves without
showing a specific amount of progress.

Press `Alt+M` to focus the measurements list. The **Field** column
contains the label and the **Value** column shows its current value.
Use the arrow keys to move between rows. The values update even in
the selected row. Selection and keyboard focus are preserved.

| Field | Meaning |
| --- | --- |
| **Status** | Transfer type and current state, from preparation through to the result. The run can still be active at 100 percent. |
| **Transferred** | Amount of data already transferred, shown with the total when the total size is known. |
| **Progress** | Percentage of the data transferred. If the required measurements are unavailable, this shows **Unknown**. |
| **Speed** | Amount of data transferred per second as reported by rclone, when available. |
| **Remaining time** | Time until completion as estimated by rclone, when available. |

Use **Run details...** to open the details of the displayed run
once it has started. Choose **Cancel transfer** and confirm with **Yes**
to request cancellation. The status shows the request until the process
stops. Any changes already made to files remain in effect.
Check the source and destination before starting again.

When the run ends, the area shows the result. Use **Hide area** to
close it. The run details remain available in **Transfer history**.
The run does not create a transfer profile.

### Queue transfers

The **Queue** tab shows all running transfers, including those you started
directly. The **Trigger** column tells you whether you started a profile
directly or queued it manually. It also identifies temporary transfers and
shows the schedule trigger for automatic jobs.

Select one or more profiles on the **Transfer profiles** tab and choose
**Add to queue** from the context menu or press `Shift+Enter`. btClone queues
the jobs in list order without asking for confirmation. A job can start
immediately if a slot is free and it does not conflict with a running transfer.
Press `Enter` alone to open profile details.

If the queue is paused, new jobs also wait until you resume it. You can
still start a single profile with **Run directly** or `Ctrl+Enter` if a
slot is free and there is no conflict. The queue stays paused. If you
already queued the same profile, that job remains in the queue and can
run again when you resume it.

Each manual job keeps the folders and settings you chose when adding it. Editing
or deleting the original profile leaves the job in the queue. At launch,
rclone uses the current files and remote settings. The result can differ
from an earlier preview. Depending on the operation, files can be
overwritten, moved or deleted.

On the **Transfer profiles** tab, the **Operation** column always shows
the operation currently saved in the profile. For example, if you switch
from **One-way sync** to **Copy** after adding a job to the queue, the
**State** column shows **Running – One-way sync (this job only)** during
the transfer. The result also identifies the operation used for that job.
If only other settings differ, such as the destination directory or
filters, the state indicates that as well. Choose **Transfer details**
from the context menu to review the settings used for the job.

To prepare a temporary transfer for later, select the **Save in the queue
for later review** checkbox in its settings. This option is already selected
and required during an active transfer. When no transfer is running, choose
**Review and queue** from the draft's context menu. Review the dry run and
choose **Release for queue** to authorize execution.

You can queue up to 128 jobs manually. Direct transfers and due scheduled
jobs do not count towards this limit. Press Enter to open details for the
selected job. The context menu includes the following actions.

| Action | Effect |
| --- | --- |
| **Move up** and **Move down** | Press `Alt+Up` or `Alt+Down` to move the job by one place. |
| **Move to top** and **Move to bottom** | Press `Alt+Home` or `Alt+End` to put it first or last among pending jobs. |
| **Put on hold** and **Release job** | btClone skips a job on hold until you release it. |
| **Remove from queue** | Delete removes the job and leaves the profile and files intact. |
| **Cancel transfer** | Choose **Yes** to request cancellation of the selected job. Changes already made remain in effect. |

By default, btClone runs jobs one at a time. Under **Tools > Preferences >
Transfers**, set **Maximum simultaneous transfer jobs** to a number from 1
to 8. This also applies to scheduled jobs. The profile controls how many
files rclone transfers at once within each job.

For example, you can copy the same documents folder to two different drives
at once. A job that moves those documents waits until the copies finish.
A job also waits if its destination overlaps another destination or the same
profile is already running. The list shows which job it is waiting for.
Independent jobs further down the list can start in the meantime. Keep the
limit at 1 if you need jobs to run in strict order.

When you use a Union remote as the source, rclone can save files in a
directory marked with `:writeback` as it reads them. Other jobs that
access that directory therefore wait even during a copy or sync.

Each running job has its own row showing progress, speed and time remaining
when rclone reports them. To cancel just one transfer, select its row and
choose **Cancel transfer** from the context menu.

Use **Total bandwidth in bytes per second (0 = unlimited)** to limit
transfer speed. With two slots and a value of `10000000`, each job gets
up to 5 MB/s, even if only one is running. A lower profile limit still
applies. At `0`, only the profile settings apply. Changes to both settings
take effect once all running transfers finish. Mounts are unaffected.

Once the **Queue** tab lists a job, use the **Pause queue** button to
prevent further jobs from starting. Running transfers can finish.
**Resume queue** also releases due scheduled jobs and remains available
even if the list has emptied. Both commands are also on the context menu
of the btClone icon in the notification area. If several deadlines pass
during a pause, each schedule catches up only once.

Holding and removing jobs applies to manual jobs. **Clear queue** asks for
confirmation before removing pending manual jobs. To withdraw a waiting
automatic job, disable its **Schedule** from the transfer profile's context
menu. A manually added copy stays in the queue.

In **Transfer history**, choose **Add to queue again** to repeat a completed,
cancelled or failed transfer. The original configuration and unchanged profile
must be available. Check both directories first after a cancellation or
failure. A temporary transfer becomes a fresh draft that requires a new
review and approval. Previews and one-time Bisync initializations cannot be
repeated this way.

When no more jobs can run, btClone summarizes the results in the status bar
and, depending on your notification settings, in a Windows notification.
By default, btClone moves on to the next job after a failure. To check the
error first, select the **Pause the queue if a job fails** checkbox under
**Tools > Preferences > Transfers**. If a manual job could not start,
for example because a remote is missing, open **Job details** to find out why.
You can release the job after correcting the problem. A schedule paused
after a failure must be re-enabled in **Schedule**.

If btClone cannot save a job's status during startup, it pauses the queue.
Once storage is available again, choose **Resume queue** to let the other
jobs run. If the affected job shows **Action required**, check **Job details**.
To try again, choose **Release job** from the context menu.

When exiting, you can keep or discard manual jobs. After a restart, saved
manual jobs normally wait for **Resume queue**. Enabled schedules continue
during this wait. Choose **Pause all jobs** to pause schedules too. An
explicit pause remains in effect for all jobs. The **Automatically resume a
running queue when btClone starts** checkbox under **Tools > Preferences >
Transfers** applies only if the queue was enabled.
An interrupted manual job with an uncertain outcome pauses the queue. Check
both directories and remove the interrupted entry before adding another job.

### Initialize Bisync and resync when needed

1. Bisync requires a saved profile with **Bisync** selected as the
   transfer type. In the profile, **Path1** is the source and
   **Path2** is the destination. After initialization, changes
   propagate in both directions.
2. Choose **Initialize / resync Bisync...** from the context menu
   to prepare the first synchronization. Select which version
   should take precedence when files differ. On resync, rclone
   merges the directories and establishes the baseline for
   comparisons. This can overwrite files or restore previously
   deleted files, so back up important data on both sides first.
3. Before confirming, check the **Dry-run report** tab and both
   directories. rclone's Bisync dry run may omit changes or leave
   it unclear which side is affected. A copy missing from the
   report can make the change look like a deletion.
4. After initialization, you can run the profile directly, queue it
   or preview it like any other transfer profile.
   You can configure conflict handling in the advanced settings.

If **Check access using the test file on both sides** is selected,
both directories must contain a file named `RCLONE_TEST` at the
same relative path before the first dry run. If you have configured
a different test filename, use that name. The filters must allow
the file on both sides.

Changes to folders or filters may require reinitialization. After
a cancelled or failed run, check the run details and the files on
both sides to assess the state. If you need a new baseline for
comparisons, start a resync manually.

## Set up schedules

Choose **Schedule...** in the context menu of a saved transfer profile
to open the dialog. Select **Enable this schedule**, then use
**Trigger** to choose when the task runs. Choose **OK** to save the
settings.

| Trigger | When it runs |
| --- | --- |
| **Interval** | At a fixed interval in minutes, measured from the start of the last scheduled run. |
| **Daily at a local time** | At the set time in the Windows time zone. |
| **Windows login** | When btClone opens through the startup option configured in Setup. After you enable the schedule or switch to this trigger, it first runs at the next Windows sign-in. |
| **After a successful transfer** | After a new successful transfer run of another selected profile. |

A queued transfer triggers the follow-up only if its settings still match the
selected profile when the transfer finishes. For example, if you change the
destination directory after adding a transfer to the queue, the queued
transfer still writes to the original directory. The follow-up does not
start. Renaming the profile alone has no effect on this trigger.

When the schedule is due, btClone runs the transfer without further
confirmation, using the saved profile and current remote settings.
Depending on the transfer type, this can overwrite, move, or delete files.
Initialize a Bisync profile before its first scheduled run.

To preview changes manually, choose **Show preview...** in the profile's
context menu. On upgrade, btClone pauses enabled schedules that previously
allowed only dry runs. It keeps their settings and history. To run the
transfer automatically, review the profile, select **Enable this schedule**,
and choose **OK**.

Schedules require btClone to be running. The main window can be hidden
in the notification area. A schedule that is due can wait while a
transfer is already running. Several missed daily or recurring
occurrences can be combined into one run.

After you save changes to a transfer profile, btClone pauses its
schedule. Open **Schedule** to review the updated profile and enable
the schedule again. Changing a remote's storage location can also
affect the destination of an already active schedule. Check any
affected schedules after such changes.

If you select the same configuration file another way, for example by
choosing it manually after automatic detection, the schedule uses the new
source only after confirmation. Open **Schedule** and check the source,
file path and working directory. Select **Enable this schedule with the
current configuration source** and confirm with **OK**. The trigger and
history are preserved.

The **Schedule** dialog shows the next scheduled time and previous
runs. A missing storage location, an unavailable configuration password,
or a failed run can pause the schedule. To investigate, use
**Run details...** on the **Transfer history** tab. After resolving the
issue, you can enable the schedule again.

## Preferences and exiting the application

Choose **Tools > Preferences...** (`Ctrl+,`) to open Preferences.

| Tab | Settings |
| --- | --- |
| **General** | Set the language, size display unit, close behavior, and notifications. The notification options are **Errors only**, **Completion and errors**, and **Quiet — status and history only**. In quiet mode, status and history remain available. |
| **Design** | Follow the Windows setting or choose a fixed light or dark appearance. |
| **Mounts** | Choose an existing folder to suggest as the default parent folder for new folder mounts. |
| **Transfers** | Set how many jobs can run at once and how much bandwidth they can use in total. You can also choose whether to pause the queue when a job fails and whether to resume a previously active queue at startup. |
| **Keyboard** | Change the global shortcut to show or hide the main window. The default is `Ctrl+Alt+Shift+C`. |

Choose **OK** to save your settings and close the dialog. Choose **Cancel**
to discard your changes. Language and appearance take effect after you
restart btClone.

**File > Hide to notification area** hides the window. Mounts,
transfers, and schedules continue running. Use the btClone icon in
the notification area or the global shortcut to reopen the window.
If the shortcut is already in use or the icon is hidden, you can
also open btClone from the Start menu.

The btClone icon's tooltip shows the version number and the number of
mounted drives and folders. If any mounts need attention, the tooltip
shows how many are affected. During uploads, it shows their combined
progress and speed when available. The tooltip refreshes every second.

**File > Exit application** (`Ctrl+Q`) exits btClone completely.
If transfers are running, btClone asks whether to cancel them all. If you
decline, btClone stays open. If mounts are active, btClone asks
before unmounting them. If safe unmounting is blocked, btClone
stays open so you can check the status.

### Shut down, restart, or sign out of Windows

Before signing out or shutting down, save all changes and close
files on mounted storage. btClone tries to unmount active mounts
automatically, even if it is unclear whether files are still open
for writing. Unsaved changes can be lost when the VFS cache is off
or in **Minimal** mode. After a successful automatic unmount, btClone
checks the cache of a writable mount. If it finds pending writes or
cannot verify the cache, the mount shows **Unmounted (resume)** at the
next start. A mount whose cache was verified clean shows **Stopped**,
unless it mounts automatically at sign-in. Detected active uploads
block safe unmounting.

If btClone prevents Windows from shutting down because of a transfer
or mount, choose **Cancel** in Windows to return to the desktop.
You can cancel a running transfer or let it finish. If a mount
is blocked, you can use **Retry safe unmount** after uploads have
finished. Once the operations are complete, start shutdown again.
Forcing shutdown can interrupt active transfers and uploads.

## Troubleshooting

| Problem | Next step |
| --- | --- |
| **rclone is missing or its executable has been replaced** | Choose **Tools > Installations...** to open the list. **Search again** refreshes it. Use **Choose rclone.exe...** to specify the executable directly. Check the version shown. |
| **The configuration is locked** | Choose **Tools > Configuration...** to open the dialog. Use **Save existing password...** to enter the current password for the file. |
| **The configuration file is missing or has changed** | **Tools > Configuration...** opens the dialog with the current path. If the default path has changed, choose **Review changed file...**. If the file is missing or damaged, choose **Restore from backup...**. If only the file contents have changed, choose **Reload**. |
| **A storage location cannot be mounted** | Possible causes include a problem with WinFsp, an unsuitable mount target, or a failed remote test. Run btClone with standard user permissions in the same Windows session as File Explorer. If the drive holding the cache is full, free up space outside the affected cache. |
| **A dry run or transfer fails** | Choose **Run details...** in Transfer history for information to help troubleshoot paths, permissions, filters, or deletion limits. A failed transfer may already have changed files. After correcting the issue, you can create a new preview if needed. |

You can read and select messages on the **Activity** tab (`Ctrl+L`).
When diagnostics are available, error dialogs show a cause and technical
information. **Copy details** copies the technical information. If the
**Original rclone error output** text field is present, you can select
and copy its text directly. It is available only in the current session.
Check it for confidential data before sharing it.

**Work files...** in the **Configuration** dialog lists remaining
temporary files. You can filter the list to show removable entries.
Use **Remove selected files...** to clean up the selected entries.
The selection details explain when a file is still needed or needs to
be checked before removal.

## Application data and uninstalling

By default, btClone stores settings, profiles, and history in
`%LOCALAPPDATA%\btClone`. Privately managed configurations may be
stored under `%APPDATA%\btClone`. **Tools > Configuration...** opens
the dialog with the actual path to the active rclone configuration file.

Before uninstalling, wait for all uploads to finish. Then exit btClone
completely and uninstall it. Uninstalling also removes the startup
shortcut created by Setup. Application data is kept by default.

Optional data cleanup removes settings, profiles, backups, saved
configuration passwords, configuration files in btClone's AppData
folders, and associated caches that btClone can identify. Pending writes
in those caches are lost. Configurations outside btClone's AppData
folders, rclone, WinFsp, and files at the storage location are preserved.
