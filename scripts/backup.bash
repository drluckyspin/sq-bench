#!/bin/bash

# -----------------------------------------------------------------------------------------------------------
# Script Name: backup.bash
# Version: 1.2.0
#
# Description: Shared helpers for checkenv.bash: timestamped backups of .env, and the check for symlinked
#              folders on the path to a file.
#
# Functions:
#   next_backup_path         : Print an unused <file>.bak.YYYYMMDDHHMMSS path
#   create_verified_backup   : Copy a file to a fresh backup and compare it; sets LAST_BACKUP_PATH
#   check_folder_links       : Warn once about each symlinked folder on the paths to the given files
#
# check_folder_links logs, so source scripts/log.bash before calling it.
# The other functions print no log messages.
# -----------------------------------------------------------------------------------------------------------
# Usage Example: source scripts/backup.bash
# -----------------------------------------------------------------------------------------------------------

# Path of the backup that create_verified_backup wrote last
LAST_BACKUP_PATH=""

# -----------------------------------------------------------------------------------------------------------
# Function: next_backup_path
# Description: Print an unused backup path, <target_file>.bak.YYYYMMDDHHMMSS. Appends -1, -2 and so on
#              when that path exists, so two runs in the same second each keep a backup. Skips symlinked
#              names too, even dangling ones, because cp would write through them. The check and the
#              copy are separate steps, so two runs at once against one project can still collide.
# Arguments: $1 = target file path
# Returns: 0; prints the backup path
# -----------------------------------------------------------------------------------------------------------
next_backup_path() {
  local target_file="$1"
  local base=""
  local candidate=""
  local suffix=1

  base="${target_file}.bak.$(date +%Y%m%d%H%M%S)"
  candidate="$base"
  while [ -e "$candidate" ] || [ -L "$candidate" ]; do
    candidate="${base}-${suffix}"
    suffix=$((suffix + 1))
  done

  printf '%s' "$candidate"
}

# -----------------------------------------------------------------------------------------------------------
# Function: create_verified_backup
# Description: Copy a target file to a fresh timestamped backup and compare the copy with the original
#              byte for byte. On success sets LAST_BACKUP_PATH.
# Arguments: $1 = target file path
# Returns: 0 on success, 1 if the copy failed or does not match the original
# -----------------------------------------------------------------------------------------------------------
create_verified_backup() {
  local target_file="$1"
  local backup_file=""

  backup_file=$(next_backup_path "$target_file")

  if ! cp "$target_file" "$backup_file" || ! cmp -s "$target_file" "$backup_file"; then
    return 1
  fi

  LAST_BACKUP_PATH="$backup_file"
  return 0
}

# -----------------------------------------------------------------------------------------------------------
# Function: check_folder_links
# Description: Warn once about each symlinked folder on the paths to the given files. Files in such a
#              folder are written where the link points. The root itself is not checked.
# Arguments: $1 = root folder, $2... = file paths, relative to the root or absolute
# Returns: 0, or 1 when a folder link does not lead to a folder
# -----------------------------------------------------------------------------------------------------------
check_folder_links() {
  local root="${1%/}"
  local seen="|"
  local file=""
  local dir=""
  shift

  for file in "$@"; do
    file="${file#"$root"/}"
    # Skip absolute paths outside the root. On macOS /tmp and /var are symlinks too.
    case "$file" in /*) continue ;; esac
    dir=$(dirname "$file")
    while [ "$dir" != "." ]; do
      if [ -L "$root/$dir" ] && [[ "$seen" != *"|$dir|"* ]]; then
        seen="$seen$dir|"
        if [ ! -d "$root/$dir" ]; then
          log_error "Folder $dir/ is a symlink that does not lead to a folder. Fix or remove $root/$dir, then run this again."
          return 1
        fi
        log_warning "Folder $dir/ is a symlink to $(readlink "$root/$dir"). Files in it are written there."
      fi
      dir=$(dirname "$dir")
    done
  done
  return 0
}
