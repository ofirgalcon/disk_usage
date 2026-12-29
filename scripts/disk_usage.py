#!/usr/local/munkireport/munkireport-python3
# Version 2.4 - mask only user-content paths; leave Library/app structure clear
"""
Disk Usage Collection Script for MunkiReport
Collects large directories under /Applications, /Library, and /Users.
"""

import os
import sys
import subprocess
import plistlib
import logging
from pathlib import Path
import time

logging.basicConfig(level=logging.WARNING, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Home top-level folders (Apple defaults). Username is always kept.
# Never used as du -I excludes (basename is global under the tree).
HOME_TOP_LEVEL = frozenset({
    'Desktop',
    'Documents',
    'Downloads',
    'Library',
    'Movies',
    'Music',
    'Pictures',
    'Public',
    'Applications',
    'Sites',
    '.Trash',
})

# Under ~/Library these hold document-like user data — mask below them.
# The rest of ~/Library (Application Support, Containers, Caches, …) stays clear.
LIBRARY_USER_CONTENT = frozenset({
    'Mobile Documents',
    'CloudStorage',
})

# Structural / generic names kept when masking inside user-content trees.
# Also refused as du -I excludes (same basename-global reason).
STRUCTURAL_NAMES = frozenset({
    *HOME_TOP_LEVEL,
    'Application Support',
    'Caches',
    'Calendars',
    'CloudStorage',
    'Containers',
    'Contacts',
    'Cookies',
    'Data',
    'Fonts',
    'Group Containers',
    'HTTPStorages',
    'Keychains',
    'LaunchAgents',
    'Logs',
    'Mail',
    'Messages',
    'Metadata',
    'Mobile Documents',
    'Preferences',
    'Reminders',
    'Safari',
    'Saved Application State',
    'Shared',
    'SyncedPreferences',
    'TemporaryItems',
    'WebKit',
    'com~apple~CloudDocs',
})

# Back-compat alias used by exclude safety checks.
STANDARD_USER_FOLDERS = STRUCTURAL_NAMES

# Wall-clock budget for one collection pass (leave headroom under scriptTimeOut).
# Per-du timeout follows this budget (no separate 120s ceiling).
DEFAULT_MAX_RUNTIME = 240

# Retry du /Users after learning -I excludes from cycle errors.
MAX_DU_EXCLUDE_RETRIES = 5

# Depth from /Users: home (1) + top-level folder (2) + 5 nested levels (matches old -d5 per folder).
USERS_DU_DEPTH = 7

# macOS du: "Can't follow symlink cycle from PATH to PATH"
_CYCLE_FROM_MARKER = "Can't follow symlink cycle from "


class DiskUsageCollector:
    def __init__(self):
        self.script_dir = Path(__file__).parent
        self.cache_dir = self.script_dir / "cache"
        self.output_file = self.cache_dir / "disk_usage.plist"

        self.cache_dir.mkdir(exist_ok=True)

        self.disk_usage_check_days = self._get_preference("DiskUsageCheckDays", 7)
        raw_min = self._get_preference("DiskUsageMinSizeBytes", 100000000)  # ~100MB
        # du -t 0 errors; negative -t inverts the filter — require a positive threshold
        if raw_min <= 0:
            logger.warning(
                f"DiskUsageMinSizeBytes={raw_min} invalid; using default 100000000"
            )
            self.min_size_bytes = 100000000
        else:
            self.min_size_bytes = raw_min
        self.mask_folder_names = self._get_preference("DiskUsageMaskFolderNames", 1)
        self.max_runtime_seconds = max(
            30, self._get_preference("DiskUsageMaxRuntimeSeconds", DEFAULT_MAX_RUNTIME)
        )
        # Per-du timeout tracks wall budget so raising MaxRuntimeSeconds actually helps
        self.du_timeout_seconds = self.max_runtime_seconds

        self.disk_usage_check_interval = self.disk_usage_check_days * 86400
        self._deadline = None
        self._incomplete = False
        # Backoff marker when a run fails before any plist exists
        self.attempt_file = self.cache_dir / "disk_usage.attempt"

    def _mark_incomplete(self, reason):
        self._incomplete = True
        logger.warning(reason)

    def _get_preference(self, key, default):
        """Read integer preference from MunkiReport defaults."""
        try:
            result = subprocess.run(
                ["defaults", "read", "/Library/Preferences/MunkiReport", key],
                capture_output=True, text=True, timeout=10
            )
            if result.returncode == 0:
                return int(result.stdout.strip())
        except (OSError, ValueError, subprocess.TimeoutExpired, subprocess.SubprocessError):
            pass
        return default

    def _time_remaining(self):
        if self._deadline is None:
            return self.du_timeout_seconds
        return max(0, self._deadline - time.monotonic())

    def _budget_exhausted(self):
        return self._deadline is not None and time.monotonic() >= self._deadline

    def _touch_output_mtime(self):
        """Refresh plist mtime so should_run() waits the normal interval after a keep-prior skip."""
        try:
            now = time.time()
            os.utime(self.output_file, (now, now))
        except OSError as e:
            logger.warning(f"Could not update mtime on {self.output_file}: {e}")

    def _record_attempt(self):
        """Record a collection attempt for should_run backoff when no plist exists yet."""
        try:
            self.attempt_file.write_text(f"{int(time.time())}\n")
        except OSError as e:
            logger.warning(f"Could not write {self.attempt_file}: {e}")

    def _clear_attempt(self):
        try:
            self.attempt_file.unlink(missing_ok=True)
        except OSError:
            pass

    def _last_activity_mtime(self):
        """Latest mtime among plist and attempt marker."""
        latest = None
        for path in (self.output_file, self.attempt_file):
            try:
                mtime = path.stat().st_mtime
            except OSError:
                continue
            if latest is None or mtime > latest:
                latest = mtime
        return latest

    def should_run(self):
        """
        Return True if collection should run.
        DiskUsageCheckDays <= 0 disables collection entirely.
        """
        if self.disk_usage_check_days <= 0:
            return False

        last = self._last_activity_mtime()
        if last is None:
            return True

        try:
            if (int(time.time()) - int(last)) < self.disk_usage_check_interval:
                return False
            return True
        except (OSError, ValueError, TypeError):
            return True

    def _is_valid_path(self, path):
        """Reject paths with control characters that could break XML/plist."""
        if '\x00' in path or any(ord(c) < 32 for c in path):
            return False
        try:
            path.encode('utf-8')
            return True
        except UnicodeEncodeError:
            return False

    def _parse_du_tree(self, stdout, target_dir):
        """Parse du stdout into total_size + directories tree, or None if unusable."""
        if not stdout or not stdout.strip():
            return None

        dir_sizes = {}
        dir_children = {}
        dir_total = 0

        for line in stdout.strip().split('\n'):
            if not line:
                continue

            parts = line.strip().split('\t')
            if len(parts) != 2:
                continue

            size_str, path = parts

            try:
                size_val = int(size_str)
            except ValueError:
                logger.warning(f"Invalid size value '{size_str}' for path '{path}', skipping")
                continue

            if not self._is_valid_path(path):
                logger.warning(f"Path contains invalid characters for XML: {path}, skipping")
                continue

            if path == 'total' or path == target_dir:
                dir_total = size_val
            else:
                dir_sizes[path] = size_val
                parent = str(Path(path).parent)
                if parent not in dir_children:
                    dir_children[parent] = []
                dir_children[parent].append(path)

        # du -c still emits `total` when -t hid every directory
        if dir_total <= 0 or dir_total * 1024 < self.min_size_bytes:
            return None

        return {
            'total_size': dir_total,
            'directories': self._build_tree(target_dir, dir_sizes, dir_children),
        }

    def _run_du_tree(self, target_dir, ignore_names=None, depth=5):
        """
        Run du and parse a size tree.
        Returns (data_or_None, stderr_text).
        """
        if self._budget_exhausted():
            self._mark_incomplete(f"Runtime budget exhausted, skipping {target_dir}")
            return None, ''

        if not os.path.isdir(target_dir) or not os.access(target_dir, os.R_OK):
            logger.warning(f"Directory {target_dir} is not accessible, skipping")
            return None, ''

        remaining = self._time_remaining()
        if remaining < 5:
            self._mark_incomplete(f"Runtime budget nearly exhausted, skipping {target_dir}")
            return None, ''

        timeout = min(self.du_timeout_seconds, remaining)
        # -P: do not follow symlinks; -I mask is basename/glob (macOS)
        cmd = ["du", "-Pkc", f"-d{depth}", "-t", str(self.min_size_bytes)]
        for name in sorted(ignore_names or []):
            cmd.extend(["-I", name])
        cmd.append(target_dir)

        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            data = self._parse_du_tree(result.stdout, target_dir)
            return data, result.stderr or ''
        except subprocess.TimeoutExpired:
            self._mark_incomplete(f"du command timed out for {target_dir}")
            return None, ''
        except Exception as e:
            logger.error(f"Error processing {target_dir}: {e}")
            return None, ''

    def process_directory(self, target_dir, ignore_names=None, depth=5):
        """Run du on a directory and return a size tree, or None."""
        data, _stderr = self._run_du_tree(target_dir, ignore_names=ignore_names, depth=depth)
        return data

    def _parse_cycle_path(self, stderr):
        """Extract the cycle path from macOS du stderr, or None."""
        if not stderr or _CYCLE_FROM_MARKER not in stderr:
            return None
        rest = stderr.split(_CYCLE_FROM_MARKER, 1)[1]
        if " to " not in rest:
            return None
        # First line only; path is before " to "
        first = rest.split('\n', 1)[0]
        return first.split(" to ", 1)[0].strip() or None

    def _path_under_users(self, path, users_root='/Users'):
        """
        Return (absolute_path, relative_parts) if path is under users_root.
        Uses abspath (not resolve) so NFS/symlink homes stay under /Users.
        """
        users = os.path.abspath(users_root)
        abs_path = os.path.abspath(path)
        if abs_path == users:
            return abs_path, ()
        prefix = users + os.sep
        if not abs_path.startswith(prefix):
            return None, None
        rel = abs_path[len(prefix):]
        parts = tuple(p for p in rel.split(os.sep) if p)
        return abs_path, parts

    def _is_safe_exclude_name(self, name):
        """Basename safe for -I: non-empty, not standard folder, no glob metacharacters."""
        if not name or name in ('.', '..'):
            return False
        if name in STANDARD_USER_FOLDERS:
            return False
        # macOS du -I uses fnmatch; metacharacters would match too broadly
        if any(c in name for c in '*?['):
            return False
        return True

    def _choose_exclude_path(self, cycle_path, users_root='/Users'):
        """
        From a cycle error path, pick a safe directory to -I.

        Only strict ancestors of the cycle path (excluding the cycle entry itself —
        -I on the cycling entry does not stop macOS du aborting).

        Prefer a mount under /Users with at least home/name depth.
        Else a non-standard home top-level folder (/Users/user/WeirdName).

        Never: /Users, whole home, or STANDARD_USER_FOLDERS (Library, Documents, …).
        """
        abs_cycle, parts = self._path_under_users(cycle_path, users_root)
        if abs_cycle is None or not parts:
            return None

        # Walk strict ancestors only (start at parent of the cycling entry)
        current = os.path.dirname(abs_cycle)
        home_top = None

        while True:
            abs_cur, cur_parts = self._path_under_users(current, users_root)
            if abs_cur is None or not cur_parts:
                break

            name = cur_parts[-1]

            # Mount at /Users/user/Name or deeper — never a whole home (1 part)
            if len(cur_parts) >= 2 and os.path.ismount(abs_cur):
                if self._is_safe_exclude_name(name):
                    return abs_cur
                # Unsafe mount name (e.g. somehow Library) — keep walking

            # Candidate: home top-level non-standard folder
            if len(cur_parts) == 2 and self._is_safe_exclude_name(name):
                home_top = abs_cur

            if len(cur_parts) <= 1:
                break

            parent = os.path.dirname(abs_cur)
            if parent == abs_cur:
                break
            current = parent

        return home_top

    def _size_from_df(self, target_dir):
        """Used KB from df for a mount point. Returns None on failure or zero used."""
        try:
            env = os.environ.copy()
            env['COLUMNS'] = '512'
            result = subprocess.run(
                ["df", "-kP", target_dir],
                capture_output=True, text=True, timeout=10, env=env
            )
            if result.returncode != 0 or not result.stdout.strip():
                return None
            lines = [ln for ln in result.stdout.strip().split('\n') if ln.strip()]
            if len(lines) < 2:
                return None

            abs_target = os.path.abspath(target_dir).rstrip('/')
            data_line = lines[-1]
            for ln in reversed(lines[1:]):
                # Prefer the line that names this mount point
                if abs_target in ln or target_dir.rstrip('/') in ln:
                    data_line = ln
                    break

            parts = data_line.split()
            if len(parts) < 2:
                return None
            # Normal: Filesystem Blocks Used ...
            # Wrapped filesystem name: Blocks Used Avail ... (first field numeric)
            if parts[0].isdigit():
                if len(parts) < 2:
                    return None
                used = int(parts[1])
            else:
                if len(parts) < 3:
                    return None
                used = int(parts[2])
            return used if used > 0 else None
        except (OSError, ValueError, subprocess.TimeoutExpired, subprocess.SubprocessError) as e:
            logger.warning(f"df failed for {target_dir}: {e}")
            return None

    def process_directory_opaque(self, target_dir):
        """
        Size an excluded directory as a single leaf (no children).

        Mounts: df used KB (avoids re-entering cycling trees).
        Non-mounts / below-threshold / df failure: return None (caller must not
        treat that as a failed collection — omit the leaf only).
        """
        if self._budget_exhausted():
            return None

        if not os.path.isdir(target_dir) or not os.access(target_dir, os.R_OK):
            return None

        if not os.path.ismount(target_dir):
            logger.warning(
                f"Excluded non-mount {target_dir}: cannot opaque-size without re-walking; "
                "omitting from totals"
            )
            return None

        size_kb = self._size_from_df(target_dir)
        if size_kb is None or size_kb * 1024 < self.min_size_bytes:
            return None

        return {
            'total_size': size_kb,
            'directories': [],
        }

    def _build_tree(self, target_dir, dir_sizes, dir_children):
        """Build the directory tree for direct children of target_dir."""
        directories = []
        if target_dir in dir_children:
            for child in dir_children[target_dir]:
                child_tree = self._build_tree_recursive(child, target_dir, dir_sizes, dir_children)
                if child_tree:
                    directories.append(child_tree)
        return directories

    def _mask_segment(self, name):
        """
        Mask a folder name: keep first 3 chars and last char (when long enough)
        so similar names (ProjectA vs ProjectB) stay distinguishable.
        """
        if not name:
            return name
        if len(name) <= 3:
            return name[0] + ('•' * (len(name) - 1))
        if len(name) == 4:
            return name[:3] + '•'
        return name[:3] + ('•' * (len(name) - 4)) + name[-1]

    def _build_tree_recursive(self, curr_dir, target_dir, dir_sizes, dir_children):
        """Recursively build the directory tree."""
        if curr_dir not in dir_sizes:
            return None

        if curr_dir == target_dir:
            display_path = "/"
        else:
            display_path = curr_dir[len(target_dir):].lstrip('/')

        entry = {
            'path': display_path,
            'size': dir_sizes[curr_dir]
        }

        if curr_dir in dir_children:
            children = []
            for child in dir_children[curr_dir]:
                child_tree = self._build_tree_recursive(child, target_dir, dir_sizes, dir_children)
                if child_tree:
                    children.append(child_tree)
            if children:
                entry['children'] = children

        return entry

    def _is_kept_segment(self, name):
        """True if this path segment should stay readable when masking."""
        if not name:
            return True
        if name in STRUCTURAL_NAMES:
            return True
        # Apple system / iCloud container ids — not personal folder names
        if name.startswith('com.apple.') or name.startswith('com~apple~'):
            return True
        return False

    def _mask_users_path(self, path):
        """
        Mask personal / user-content folder names under /Users.

        Keep: username, Apple home top-level names, and nearly all of ~/Library
        (app/OS structure). Mask: custom home top-level folders, and children
        under Desktop/Documents/Downloads/Movies/Music/Pictures, plus under
        Library/Mobile Documents and Library/CloudStorage.
        """
        if not self.mask_folder_names or not path or path == '/':
            return path
        parts = path.split('/')
        if not parts:
            return path

        out = [parts[0]]  # username always kept
        if len(parts) == 1:
            return path

        top = parts[1]

        # ~/Library — leave app/OS structure clear; only mask user-doc subtrees
        if top == 'Library':
            out.append('Library')
            if len(parts) == 2:
                return '/'.join(out)
            sub = parts[2]
            if sub in LIBRARY_USER_CONTENT:
                out.append(sub)
                for part in parts[3:]:
                    out.append(part if self._is_kept_segment(part) else self._mask_segment(part))
                return '/'.join(out)
            out.extend(parts[2:])
            return '/'.join(out)

        # Standard home folders that hold user files — mask custom children
        if top in HOME_TOP_LEVEL:
            out.append(top)
            for part in parts[2:]:
                out.append(part if self._is_kept_segment(part) else self._mask_segment(part))
            return '/'.join(out)

        # Custom home top-level (Projects, code dirs, tool mounts, …) — user data
        for part in parts[1:]:
            out.append(part if self._is_kept_segment(part) else self._mask_segment(part))
        return '/'.join(out)

    def _mask_users_tree(self, nodes):
        """Apply folder-name masking to a /Users tree (username kept)."""
        if not self.mask_folder_names or not nodes:
            return nodes
        masked = []
        for node in nodes:
            entry = {
                'path': self._mask_users_path(node['path']),
                'size': node['size'],
            }
            if node.get('children'):
                entry['children'] = self._mask_users_tree(node['children'])
            masked.append(entry)
        return masked

    def _splice_users_leaf(self, home_nodes, exclude_path, size_kb, users_root='/Users'):
        """
        Insert an opaque leaf using the full unmasked /Users-relative path.
        Never overwrites an existing node that still has children.

        Returns KB to add to the grand /Users total (size_kb for new leaf,
        size_kb - old for replace), or None on failure.
        """
        abs_excl, parts = self._path_under_users(exclude_path, users_root)
        if abs_excl is None or len(parts) < 2:
            logger.warning(f"Exclude path too shallow or not under {users_root}: {exclude_path}")
            return None

        username = parts[0]
        # Unmasked path — caller masks the tree after all splices
        leaf_path = '/'.join(parts)

        home = None
        for node in home_nodes:
            if node.get('path') == username:
                home = node
                break
        if home is None:
            home = {'path': username, 'size': 0, 'children': []}
            home_nodes.append(home)

        kids = home.setdefault('children', [])
        for child in kids:
            if child.get('path') != leaf_path:
                continue
            if child.get('children'):
                logger.warning(
                    f"Refuse to overwrite existing tree node {leaf_path} with opaque leaf"
                )
                return None
            old = int(child.get('size') or 0)
            child['size'] = size_kb
            home['size'] = int(home.get('size') or 0) - old + size_kb
            return size_kb - old

        kids.append({'path': leaf_path, 'size': size_kb})
        home['size'] = int(home.get('size') or 0) + size_kb
        return size_kb

    def _discover_user_mounts(self, users_root='/Users'):
        """
        Find mount points at /Users/<user>/<name> (home top-level only).
        Used to -I them before the first du so cycling mounts (OrbStack) are skipped.
        """
        found = []
        try:
            homes = sorted(Path(users_root).iterdir(), key=lambda p: p.name.lower())
        except OSError as e:
            logger.warning(f"Cannot list {users_root} for mount discovery: {e}")
            return found

        for home in homes:
            if home.is_symlink() or not home.is_dir() or home.name.startswith('.'):
                continue
            try:
                entries = home.iterdir()
            except OSError:
                continue
            for entry in entries:
                if entry.is_symlink() or not entry.is_dir():
                    continue
                path = str(entry)
                if not os.path.ismount(path):
                    continue
                name = entry.name
                if not self._is_safe_exclude_name(name):
                    continue
                found.append(path)
        return found

    def process_users_directory(self):
        """
        Collect /Users with one du; pre-exclude home top-level mounts, then
        on symlink-cycle failure -I a safe folder and retry.
        Excluded mounts are sized with df and spliced in as opaque leaves.
        """
        users_root = '/Users'
        if not os.path.isdir(users_root):
            return None

        ignore_names = set()
        exclude_paths = []  # full paths we chose to exclude (for opaque sizing)

        # Skip known mounts on the first du (avoids a wasted full walk that hits a cycle)
        mounts = self._discover_user_mounts(users_root)
        names_seen = {}
        for mount_path in mounts:
            name = os.path.basename(mount_path)
            names_seen.setdefault(name, []).append(mount_path)
        for name, paths in names_seen.items():
            if len(paths) > 1:
                logger.warning(
                    f"du -I {name!r} is basename-global; will skip all matching paths: "
                    + ", ".join(paths)
                )

        for mount_path in mounts:
            name = os.path.basename(mount_path)
            if mount_path not in exclude_paths:
                exclude_paths.append(mount_path)
            if name in ignore_names:
                continue
            ignore_names.add(name)
            logger.warning(f"Pre-excluding mount {mount_path} (-I {name}) before du /Users")

        data = None

        for attempt in range(MAX_DU_EXCLUDE_RETRIES + 1):
            if self._budget_exhausted():
                self._mark_incomplete("Runtime budget exhausted while scanning /Users")
                break

            data, stderr = self._run_du_tree(
                users_root,
                ignore_names=ignore_names,
                depth=USERS_DU_DEPTH,
            )
            if data:
                break

            cycle_path = self._parse_cycle_path(stderr)
            if not cycle_path:
                self._mark_incomplete(
                    "du /Users produced no usable total (no cycle path to exclude)"
                )
                break

            if attempt >= MAX_DU_EXCLUDE_RETRIES:
                self._mark_incomplete(
                    f"du /Users still failing after {MAX_DU_EXCLUDE_RETRIES} exclude retries"
                )
                break

            exclude = self._choose_exclude_path(cycle_path, users_root)
            if not exclude:
                self._mark_incomplete(
                    f"No safe -I exclude for cycle at {cycle_path} "
                    "(refusing standard folders like Library)"
                )
                break

            name = os.path.basename(exclude)
            if exclude in exclude_paths:
                self._mark_incomplete(f"Exclude path already tried: {exclude}")
                break

            if not self._is_safe_exclude_name(name):
                self._mark_incomplete(f"Refusing unsafe -I name {name!r} for {exclude}")
                break

            if name in ignore_names:
                # Basename already -I'd; another path with same name still needs opaque
                # sizing, but retrying du will not help this cycle.
                if exclude not in exclude_paths:
                    exclude_paths.append(exclude)
                self._mark_incomplete(
                    f"Cycle remains after -I {name!r}; cannot exclude additional path "
                    f"{exclude} by basename"
                )
                break

            logger.warning(
                f"du /Users hit symlink cycle; excluding {exclude} (-I {name}), "
                f"retry {attempt + 1}/{MAX_DU_EXCLUDE_RETRIES}"
            )
            ignore_names.add(name)
            exclude_paths.append(exclude)

        if not data:
            logger.warning("No usable disk usage data for /Users")
            return None

        # Splice opaque leaves on unmasked tree, then mask once (avoids mask collisions)
        directories = data['directories']
        total = data['total_size']

        for excl in exclude_paths:
            opaque = self.process_directory_opaque(excl)
            if not opaque:
                # Below threshold, df failed, or non-mount — omit leaf only
                logger.warning(f"Omitting opaque size for excluded path {excl}")
                continue
            size_kb = opaque['total_size']
            delta = self._splice_users_leaf(directories, excl, size_kb, users_root)
            if delta is None:
                logger.warning(f"Could not splice opaque leaf for {excl}")
                continue
            total += delta

        directories = self._mask_users_tree(directories)

        # Valid total with empty directories is OK (all homes under threshold)
        return {
            'total_size': total,
            'directories': directories or [],
            'incomplete': self._incomplete,
        }

    def collect_disk_usage(self):
        """Main collection function."""
        if not self.should_run():
            return

        self._deadline = time.monotonic() + self.max_runtime_seconds
        self._incomplete = False
        collected_data = []

        for target_dir in ['/Applications', '/Library']:
            if self._budget_exhausted():
                self._mark_incomplete("Runtime budget exhausted before finishing system directories")
                break
            data = self.process_directory(target_dir)
            if data:
                collected_data.append({
                    'path': target_dir,
                    'size': data['total_size'],
                    'directories': data['directories']
                })
            elif os.path.isdir(target_dir):
                self._mark_incomplete(f"No usable disk usage data for {target_dir}")

        if not self._budget_exhausted():
            users_data = self.process_users_directory()
            if users_data:
                collected_data.append({
                    'path': '/Users',
                    'size': users_data['total_size'],
                    'directories': users_data['directories']
                })
                if users_data.get('incomplete'):
                    self._incomplete = True
            else:
                self._mark_incomplete("No usable disk usage data for /Users")
        else:
            self._mark_incomplete("Runtime budget exhausted before scanning /Users")

        if not collected_data:
            logger.warning("No disk usage data collected")
            if self.output_file.exists():
                self._touch_output_mtime()
            else:
                self._record_attempt()
            return

        # Incomplete: keep prior full report; refresh mtime so we do not rescan every preflight
        if self._incomplete:
            if self.output_file.exists():
                logger.warning(
                    "Incomplete collection; keeping previous disk_usage.plist"
                )
                self._touch_output_mtime()
                return
            logger.warning(
                "Incomplete collection and no prior plist; not writing partial report"
            )
            self._record_attempt()
            return

        self.save_plist({
            'timestamp': int(time.time()),
            'target_directories': collected_data
        })
        self._clear_attempt()

    def save_plist(self, data):
        """Atomically write validated plist to the cache file."""
        try:
            if not self._validate_plist_data(data):
                raise Exception("Generated plist data failed validation")

            temp_file = self.output_file.with_suffix('.tmp')
            with open(temp_file, 'wb') as f:
                plistlib.dump(data, f)

            try:
                with open(temp_file, 'rb') as f:
                    test_data = plistlib.load(f)
                if not isinstance(test_data, dict) or 'target_directories' not in test_data:
                    raise Exception("Generated plist has invalid structure")
            except Exception as e:
                logger.error(f"Generated plist file is invalid: {e}")
                temp_file.unlink(missing_ok=True)
                raise Exception(f"Generated plist validation failed: {e}")

            temp_file.rename(self.output_file)

        except Exception as e:
            logger.error(f"Error saving plist: {e}")
            raise

    def _validate_plist_data(self, data):
        """Validate that the data structure is safe for plist generation."""
        try:
            if not isinstance(data, dict):
                return False
            if 'target_directories' not in data:
                return False
            if not isinstance(data['target_directories'], list):
                return False

            for target_dir in data['target_directories']:
                if not isinstance(target_dir, dict):
                    return False
                if 'path' not in target_dir or not isinstance(target_dir['path'], str):
                    return False
                if 'directories' in target_dir:
                    if not self._validate_directory_structure(target_dir['directories']):
                        return False
            return True
        except Exception as e:
            logger.warning(f"Data validation error: {e}")
            return False

    def _validate_directory_structure(self, directories):
        """Recursively validate directory structure."""
        if not isinstance(directories, list):
            return False

        for directory in directories:
            if not isinstance(directory, dict):
                return False
            if 'path' not in directory or not isinstance(directory['path'], str):
                return False
            if 'size' not in directory or not isinstance(directory['size'], int):
                return False
            if not self._is_valid_path(directory['path']):
                return False
            if 'children' in directory:
                if not self._validate_directory_structure(directory['children']):
                    return False
        return True


def main():
    try:
        collector = DiskUsageCollector()
        collector.collect_disk_usage()
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
