Disk Usage Module
==============

This module provides a visual representation of disk usage for the /Applications, /Library and /Users directories on macOS systems.

Features
---

- Tree view of large directories (default >100MB) in /Applications, /Library and /Users
- Visual representation of disk usage with file size information
- Listings showing disk usage across multiple machines
- Client-side data collection with configurable frequencies
- Optional masking of non-standard folder names under /Users

Requirements
---

- macOS (the script uses plist format)
- MunkiReport 5.x
- No separate jsTree install needed — the tree library ships with this module (`js/`)

Installation
---

1. Install as `ofirgalcon/disk_usage` into `local/modules/disk_usage` (or via Composer, copy/link it into `local/modules/disk_usage` or add its vendor path to `MODULE_SEARCH_PATHS` — stock MunkiReport 5 does not scan `vendor/ofirgalcon` by default). Add `disk_usage` to `MODULES` in `.env`.
2. Run `php please migrate` explicitly (do not rely on startup).
3. Rebuild/reinstall the MunkiReport client package (MunkiReport Python 3) so Macs download the `disk_usage.py` collector. Server deploy alone does not put the collector on Macs.
4. Verify after a check-in; a first scan can take up to `DiskUsageMaxRuntimeSeconds`.

How It Works
---

The module uses a client-side Python script that runs on macOS machines to collect disk usage information from the /Applications, /Library and /Users directories. This data is stored in a plist file, which is then automatically uploaded to the MunkiReport server.

### Data Collection

The client script (`disk_usage.py`):

1. Uses the `du` command to collect size information for directories
2. Focuses on directories at or above `DiskUsageMinSizeBytes` (default ~100MB) to keep data manageable
3. Scans `/Applications` and `/Library` with one `du` each; scans `/Users` with one `du` (depth 7 so nesting matches the old per-folder detail)
4. Before `du /Users`, pre-excludes home top-level **mounts** (e.g. `~/OrbStack`) via `-I`, then sizes them with `df` as opaque leaves (below-threshold / failed `df` omits that leaf only — does not fail the run). If a symlink-cycle still occurs, walks up to a **safe** exclude (never `Library` / other Apple standard folders) and retries
5. Creates a hierarchical structure of directories in plist format
6. Runs at regular intervals (configurable); set `DiskUsageCheckDays` to `0` to disable

**Note on totals:** `/Users` size is the `du` total plus opaque excluded mounts that clear the size threshold. macOS `-I` matches by **basename** (global under the tree). Standard folders (`Library`, `Documents`, …) are never `-I` excludes. Incomplete runs keep the previous plist (and refresh its mtime); if there is no prior plist, an attempt marker provides the same backoff. Permission errors alone do not trigger exclude/retry.

### Configuration

The frequency of disk usage data collection can be configured on client machines:

```bash
# Set checking interval to 14 days (default is 7 days)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageCheckDays -int 14

# Disable automatic checks (script exits without collecting)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageCheckDays -int 0

# Set minimum directory size to track (bytes threshold for du -t; default 100000000 ≈ 100MB)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageMinSizeBytes -int 100000000

# Wall-clock budget for one collection pass in seconds (default 240)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageMaxRuntimeSeconds -int 240

# Mask non-standard folder names under /Users (default is 1 = on)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageMaskFolderNames -int 1

# Disable folder-name masking (show full paths)
sudo defaults write /Library/Preferences/MunkiReport DiskUsageMaskFolderNames -int 0
```

The `DiskUsageMinSizeBytes` setting controls the minimum size of directories that will be tracked:
- Default value is 100000000 (~100MB)
- Higher values reduce the amount of data collected and improve performance
- Lower values provide more detailed information but may increase report size

`DiskUsageMaxRuntimeSeconds` caps the whole collection pass and each `du` (default 240). When the budget is exhausted or a scan is incomplete, the previous `disk_usage.plist` is kept and its mtime is refreshed so the client does not retry every preflight. Raise this (and `scriptTimeOut`) on machines with very large disks.

### Folder name masking (`DiskUsageMaskFolderNames`)

When enabled (default), paths under `/Users` are rewritten before upload. Goal: **mask personal / user-content names only**, not app or OS structure.

- The user short name is **kept** (`alice/...`)
- Almost all of `~/Library` is **kept** (Application Support, Containers, Caches, vendor/app folders, …)
- Under `Library/Mobile Documents` and `Library/CloudStorage`, custom folder names are **masked** (document-like user data)
- Under Desktop / Documents / Downloads / Movies / Music / Pictures, custom children are **masked**
- Custom home top-level folders (e.g. `Projects`) are **masked**
- Structural names (`.Trash`, `Data`, `com.apple.*`, `com~apple~CloudDocs`, …) stay readable when they appear in a masked tree
- Masked segments use the **first 3 characters**, bullets, and the **last character** when long enough (`ProjectFiles` → `Pro•••••••s`)
- `/Applications` and `/Library` (system) are not masked

Masking runs on the client so unmasked personal folder names are not stored on the server. Delete the cached plist **and the `disk_usage.attempt` marker** in the client cache directory, then re-run the client after changing this pref — a recent attempt marker alone suppresses collection. When checking whether a rescan happened, look at the timestamp *inside* the plist: an incomplete scan can refresh the file's modification time without refreshing its contents.

Timeout Configuration
---

Disk usage scans can take a long time on large volumes. Align the MunkiReport preflight script timeout with the collection budget:

```bash
# Preflight must be longer than DiskUsageMaxRuntimeSeconds (default 240)
# Example: 300 seconds
sudo defaults write /Library/Preferences/MunkiReport scriptTimeOut 300
```

If `scriptTimeOut` is lower than the collection budget, the runner may kill the script before it finishes and leave a stale plist.

Data Display
---

The server-side displays:

1. A tree view of directories organized hierarchically
2. Size information for each directory
3. A listing showing disk usage across multiple machines

Table Schema
---

* id (int) - Unique id
* serial_number (string) - Serial number of Mac
* timestamp (BIGINT) - Unix timestamp (seconds) when data was collected
* library_size (BIGINT) - Size of /Library directory in KB
* users_size (BIGINT) - Size of /Users directory in KB
* applications_size (BIGINT) - Size of /Applications directory in KB
* total_size (BIGINT) - library_size + users_size + applications_size in KB
* data (LONGTEXT, nullable) - Complete directory structure data in JSON format

Module Structure
---

- `provides.yml` - Defines client tabs and listings
- `views/` - Contains views and configurations:
  - `disk_usage_tab.php` - PHP-based tab view with interactive tree display
  - `disk_usage_listing.yml` - YAML configuration for listings
- `js/` - JavaScript files for the UI components (including jsTree)
- `scripts/` - Client-side scripts for collecting disk usage data:
  - `disk_usage.py` - Main script that collects directory sizes
  - `install.sh` - Installation script
  - `uninstall.sh` - Uninstallation script
- `migrations/` - Database migration files
- `locales/` - Localization files
- `disk_usage_model.php` - Database model for storing and retrieving disk usage data
- `disk_usage_controller.php` - Controller for handling API requests

Troubleshooting
---

- If no data appears, check that the client script is properly installed and running
- Look for error messages in the MunkiReport logs
- Verify `disk_usage.plist` exists in the client's MunkiReport cache directory
- If scans never complete, raise `DiskUsageMaxRuntimeSeconds` and `scriptTimeOut`
- Confirm `DiskUsageCheckDays` is not set to `0` (disabled)
- **Forced rescan still not running**: remove both `disk_usage.plist` and the `disk_usage.attempt` marker from the client cache, then confirm `DiskUsageCheckDays` is not `0` and `scriptTimeOut` is greater than `DiskUsageMaxRuntimeSeconds`.

License
---

See main MunkiReport license.

Author
---

ofirgalcon
