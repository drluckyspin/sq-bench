#!/bin/bash

# -----------------------------------------------------------------------------------------------------------
# Script Name: checkenv.bash
# Version: 1.11.1
#
# This script checks for the existence of .env files and ensures that all required environment variables are set.
#
# For each file, check the following:
#
#  1. If the .env file doesn't exist, it creates one from .env.example
#  2. Checks that all required variables from .env.example are present
#  3. Checks that all variables have values. Templates use KEY="" for an intentional empty value. A comment after
#     KEY= is not a value: "KEY= # note" is empty, as it is in the shell, and "KEY=#fff" is not.
#
#  The script also supports a --merge option that allows you to merge
#  existing .env files with .env.example files.
#
#  With --merge, the script brings the .env file up to date with .env.example without asking:
#  - A missing .env file is created from .env.example
#  - A .env file with a NAME=value line for every variable in .env.example, none of them empty, is left as it is
#  - Otherwise the .env file is backed up to .env.bak.<timestamp> and replaced with a merged version, in which:
#    - Existing values in your .env file are preserved, including quoted values that span several lines
#    - Missing and empty variables are filled with values from .env.example. A comment after an empty value in .env
#      is not kept, as comments come from .env.example.
#    - Variables that are only in your .env are kept, after the lines from .env.example
#    - Lines in your .env that are not NAME=value, such as "NAME = value", are kept at the end
#    - Comments and formatting come from .env.example
#    - When a variable is set more than once, the last value counts, as it does for dotenv readers
#  - A quoted value that is never closed stops the merge, and .env is left as it is
#  - The output names variables and line numbers, never values, because it can end up in a CI log
#
#  Note: when using --merge, no user interaction is required. Useful for CI/CD pipelines.
#
#  NOTE FOR AGENTS: optional variables (API keys the app can ask for, tokens only some auth modes use, debug
#  overrides) are NOT a reason to skip or weaken this check. Write them as KEY="" in .env.example. The literal
#  "" counts as an explicit value, so both the template check and the .env check pass. Dotenv parsers (Node
#  parseEnv, python-dotenv, docker compose) still read it as an empty string. A bare KEY= in .env.example is
#  rejected on purpose, with or without a comment after it. Fix the template; do not work around the check.
#
# -----------------------------------------------------------------------------------------------------------
# Usage:
#   ./checkenv.bash [OPTIONS] [env_file_path1] [env_file_path2] ...
#
# Arguments:
#   env_file_path   Path to .env file to check (default: .env)
#
# Options:
#   -h, --help      Show this help message and exit
#   -v, --verbose   Enable verbose output
#   --merge         Replace .env with a merge of .env and .env.example, after backing it up
#
# Examples:
#   ./checkenv.bash                                    # Check only .env
#   ./checkenv.bash .env.test                          # Check only .env.test
#   ./checkenv.bash .env apps/frontend/.env            # Check both files in order
#   ./checkenv.bash --merge                            # Back up .env and merge .env.example into it
#   ./checkenv.bash --merge .env.test                  # The same for .env.test and .env.test.example
#   ./checkenv.bash --verbose .env.test                # Verbose output while checking .env.test
# -----------------------------------------------------------------------------------------------------------

# shellcheck source=scripts/log.bash
# shellcheck disable=SC1091,SC2034
# shellcheck disable=SC1091
source "$(dirname "$0")/log.bash"

load_backup_lib() {
  local lib
  lib="$(dirname "$0")/backup.bash"
  [ -f "$lib" ] || return 1
  # shellcheck source=scripts/backup.bash
  # shellcheck disable=SC1091
  source "$lib"
}

require_backup_lib() {
  local env_file="$1"
  local output_file="$2"

  load_backup_lib && return 0
  log_error "Missing $(dirname "$0")/backup.bash, which checkenv.bash needs to back up ${DIM}$env_file${RESET}"
  log_error " ${DIM}$env_file${RESET} is unchanged. The merged result is in ${DIM}$output_file${RESET}, which you can copy over by hand after you save a copy of ${DIM}$env_file${RESET}."
  log_error " Restore scripts/backup.bash from git"
  return 1
}

# -----------------------------------------------------------------------------------------------------------
# Global variables
# -----------------------------------------------------------------------------------------------------------
ENV_FILES=()
MERGE_MODE=false
VERBOSE=false

# -----------------------------------------------------------------------------------------------------------
# Function: show_help
# Description: Display help message and exit
# -----------------------------------------------------------------------------------------------------------
show_help() {
  log_separator
  log "${BLUE}Usage${RESET}: $0 [OPTIONS] [env_file_path1] [env_file_path2] ..."
  log ""
  log "${BLUE}Arguments${RESET}:"
  log "  env_file_path   ${DIM}Path to .env file to check (default: .env)${RESET}"
  log ""
  log "${BLUE}Options${RESET}:"
  log "  -h, --help      ${DIM}Show this help message and exit${RESET}"
  log "  -v, --verbose   ${DIM}Enable verbose output${RESET}"
  log "  --merge         ${DIM}Replace .env with a merge of .env and .env.example, after backing it up${RESET}"
  log ""
  log "${BLUE}Examples${RESET}:"
  log_dim "  $0                                    # Check only .env"
  log_dim "  $0 .env.test                          # Check only .env.test"
  log_dim "  $0 .env apps/frontend/.env            # Check both files in order"
  log_dim "  $0 --merge                            # Back up .env and merge .env.example into it"
  log_dim "  $0 --merge .env.test                  # The same for .env.test and .env.test.example"
  log_dim "  $0 --verbose .env.test                # Verbose output while checking .env.test"
  log ""
  log "${BLUE}What this script does${RESET}:"
  log_dim "  1. Checks if .env files exist, creates them from .env.example if missing"
  log_dim "  2. Validates that all required variables from .env.example are present"
  log_dim "  3. Ensures all variables have non-empty values"
  log_dim "  4. In merge mode: fills missing and empty variables from .env.example and replaces .env,"
  log_dim "     after a backup. Creates a missing .env, and leaves a complete one as it is"
}

# -----------------------------------------------------------------------------------------------------------
# Function: parse_arguments
# Description: Parse command line arguments
# -----------------------------------------------------------------------------------------------------------
parse_arguments() {
  while [[ $# -gt 0 ]]; do
    case $1 in
      -h | --help)
        show_help
        exit 0
        ;;
      -v | --verbose)
        VERBOSE=true
        shift
        ;;
      --merge)
        MERGE_MODE=true
        shift
        ;;
      -*)
        log_error "Unknown option $1"
        log ""
        log "Use --help for usage information"
        exit 1
        ;;
      *)
        ENV_FILES+=("$1")
        shift
        ;;
    esac
  done

  # If no files provided, default to .env
  if [[ ${#ENV_FILES[@]} -eq 0 ]]; then
    ENV_FILES=(.env)
  fi
}

# -----------------------------------------------------------------------------------------------------------
# Main functional methods
# -----------------------------------------------------------------------------------------------------------

# -----------------------------------------------------------------------------------------------------------
# Function: main
# Description: Main function that orchestrates the environment checking process
# -----------------------------------------------------------------------------------------------------------
main() {
  # Parse command line arguments first
  parse_arguments "$@"

  log_separator
  log_info "Check environment variables"

  # Process each file
  process_env_files
}

# -----------------------------------------------------------------------------------------------------------
# Function: process_env_files
# Description: Process all specified environment files
# -----------------------------------------------------------------------------------------------------------
process_env_files() {
  local exit_code=0

  # Get fancy!
  formatted_files=""
  for file in "${ENV_FILES[@]}"; do
    if [ -n "$formatted_files" ]; then
      formatted_files="$formatted_files,"
    fi
    formatted_files="$formatted_files'$file'"
  done
  log "Checking environment variables for [${DIM}$formatted_files${RESET}]"

  if load_backup_lib; then
    check_folder_links "$PWD" "${ENV_FILES[@]}" || return 1
  else
    log_dim " Skipped the symlinked-folder check because scripts/backup.bash is missing"
    log_dim " Restore scripts/backup.bash from git"
  fi

  # Process each file in order
  for env_file in "${ENV_FILES[@]}"; do
    log_indent log_verbose "Processing '$env_file'"

    # Protection: Never process .env.example as a target file
    if [ "$env_file" = ".env.example" ]; then
      log_error " Cannot process .env.example as a target file - this is a template file."
      log_error " Please specify a different target file (e.g., .env)."
      log_error " Skipping '$env_file'..."
      log
      continue
    fi

    if [ "$MERGE_MODE" = true ]; then
      # Merge mode: bring the file up to date without asking
      if ! update_env_file "$env_file"; then
        exit_code=1
        break
      fi
    else
      # Normal mode: check and validate environment file
      if ! check_env_file "$env_file"; then
        exit_code=1
      fi
    fi
  done

  return "$exit_code"
}

# -----------------------------------------------------------------------------------------------------------
# Function: check_env_file
# Description: Check and validate a single environment file
# -----------------------------------------------------------------------------------------------------------
check_env_file() {
  local env_file="$1"
  local example_file

  example_file=$(get_example_file "$env_file")
  check_example_empty_values "$example_file" || return 1

  # Check if .env file exists, and if not attempt to create one.
  check_env_exists "$env_file"

  # Check if all environment variables are present
  if ! check_env_vars "$env_file"; then
    # If check failed and user didn't choose to merge, continue to next file
    return 1
  fi

  # Check if all environment variables have values
  if ! check_env_values "$env_file"; then
    # If check failed and user didn't choose to merge, continue to next file
    return 1
  fi

  log
}

# Function to get the example file name based on the env file name
get_example_file() {
  local env_file="$1"
  local env_dir
  local env_basename
  local example_file

  env_dir=$(dirname "$env_file")
  [ "$env_dir" = "." ] && env_dir="$(pwd)"
  env_basename=$(basename "$env_file")

  # Replace .env with .env.example, or add .example before the extension
  if [[ "$env_basename" =~ ^\.env$ ]]; then
    example_file="$env_dir/.env.example"
  else
    # For files like .env.tunnels, create .env.tunnels.example
    example_file="$env_dir/${env_basename}.example"
  fi

  echo "$example_file"
}

check_example_empty_values() {
  local example_file="$1"
  local empty_vars=""
  local var
  local i

  [ -f "$example_file" ] || return 0
  read_example_file "$example_file" || return 1

  for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
    if [ "${EXAMPLE_TYPE[$i]}" = var ] && is_empty_value "${EXAMPLE_TEXT[$i]#*=}"; then
      empty_vars="$empty_vars ${EXAMPLE_NAME[$i]}"
    fi
  done

  if [ -z "$empty_vars" ]; then
    return 0
  fi

  log_error " ${DIM}$example_file${RESET} has variables without explicit values:"
  for var in $empty_vars; do
    log_error "  - $var="
  done
  log_error " Use ${DIM}KEY=value${RESET} for required values or ${DIM}KEY=\"\"${RESET} for intentional empty values."
  return 1
}

# -----------------------------------------------------------------------------------------------------------
# Reading env files
#
# parse_env_file splits a file into entries, in the PARSED_* arrays. An entry is one line, or all the lines of a
# value that goes on over several lines. Its type is:
#   var    NAME=value
#   blank  an empty line or a comment
#   other  anything else, such as "NAME = value" or "export NAME=value"
# -----------------------------------------------------------------------------------------------------------
PARSED_TYPE=()
PARSED_NAME=()
PARSED_TEXT=()
PARSED_LINE=()

# Succeed when the quote closes in the text, and set AFTER_QUOTE to what follows it. A backslash escapes a
# double quote, not a single one.
find_closing_quote() {
  local text="$1"
  local quote="$2"
  local pattern="^[^']*'"

  [ "$quote" = '"' ] && pattern='^([^"\\]|\\.)*"'
  [[ "$text" =~ $pattern ]] || return 1
  AFTER_QUOTE="${text:${#BASH_REMATCH[0]}}"
}

# Succeed when the text after NAME= sets nothing: only spaces, or spaces and then a comment. As in the shell, a # with
# no space before it is part of the value.
is_empty_value() {
  [[ "$1" =~ ^([[:space:]]+(#.*)?)?$ ]]
}

# Returns 1, after logging the line number but never the value, when a quoted value is not closed
parse_env_file() {
  local file="$1"
  local own_line_names="${2:-}" # " A B ", or "*" for all: a line that sets one of these never continues a value
  local next_name
  local assignment='^([[:space:]]*(export[[:space:]]+)?)([A-Za-z_][A-Za-z0-9_]*)([[:space:]]*)=(.*)$'
  local blank='^[[:space:]]*(#|$)'
  local after_value='^[[:space:]]*(#.*)?$'
  local base64_end='^[[:space:]]*[A-Za-z0-9_]+==?[[:space:]]*$'
  local lines=()
  local line
  local text
  local type
  local name
  local value
  local after_equals
  local quote
  local closed
  local index=0
  local start
  local count=0

  PARSED_TYPE=()
  PARSED_NAME=()
  PARSED_TEXT=()
  PARSED_LINE=()

  while IFS= read -r line || [ -n "$line" ]; do
    lines[${#lines[@]}]="$line"
  done <"$file"

  while [ "$index" -lt "${#lines[@]}" ]; do
    line="${lines[$index]}"
    start=$((index + 1))
    text="$line"
    type=other
    name=""

    if [[ "$line" =~ $blank ]]; then
      type=blank
    elif [[ "$line" =~ $assignment ]]; then
      name="${BASH_REMATCH[3]}"
      [ -z "${BASH_REMATCH[1]}${BASH_REMATCH[4]}" ] && type=var
      after_equals="${BASH_REMATCH[5]}"
      value="${after_equals#"${after_equals%%[![:space:]]*}"}"
      quote="${value:0:1}"

      if [[ "$quote" == [\"\'] ]]; then
        if ! find_closing_quote "${value:1}" "$quote"; then
          closed=false
          while [ "$((index + 1))" -lt "${#lines[@]}" ]; do
            index=$((index + 1))
            text="$text"$'\n'"${lines[$index]}"
            if find_closing_quote "${lines[$index]}" "$quote"; then
              # Text after the quote means it opened another value, so this one was never closed
              [[ "$AFTER_QUOTE" =~ $after_value ]] && closed=true
              break
            fi
          done
          if [ "$closed" = false ]; then
            log_error "Cannot read $name on line $start of ${DIM}$file${RESET}: its quoted value is not closed"
            return 1
          fi
        fi
      elif ! is_empty_value "$after_equals"; then
        # A trailing backslash continues the value, unless the next line is a comment, a blank line or sets a variable,
        # in any form. A word with nothing after its = is the end of a base64 key, unless its name is in own_line_names.
        # A line with more after it is read as a variable, because dropping a real one is worse than keeping one too
        # many. A backslash at the end of a comment continues nothing, so an empty or comment-only value skips this.
        while [[ "${lines[$index]}" == *\\ ]] && [ "$((index + 1))" -lt "${#lines[@]}" ]; do
          line="${lines[$((index + 1))]}"
          [[ "$line" =~ $blank ]] && break
          if [[ "$line" =~ $assignment ]]; then
            next_name="${BASH_REMATCH[3]}"
            [[ "$own_line_names" == "*" || "$own_line_names" == *" $next_name "* || ! "$line" =~ $base64_end ]] && break
          fi
          index=$((index + 1))
          text="$text"$'\n'"$line"
        done
      fi
    fi

    PARSED_TYPE[count]="$type"
    PARSED_NAME[count]="$name"
    PARSED_TEXT[count]="$text"
    PARSED_LINE[count]="$start"
    count=$((count + 1))
    index=$((index + 1))
  done

  return 0
}

# Parse the example file into the EXAMPLE_* arrays. A template lists its variables one by one, so a trailing backslash
# never takes in the next one.
read_example_file() {
  parse_env_file "$1" "*" || return 1
  EXAMPLE_TYPE=("${PARSED_TYPE[@]}")
  EXAMPLE_NAME=("${PARSED_NAME[@]}")
  EXAMPLE_TEXT=("${PARSED_TEXT[@]}")
}

# Parse the env file into the ENV_* arrays. Read the example file first, if there is one.
read_env_file() {
  local names=" "
  local i

  for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
    [ "${EXAMPLE_TYPE[$i]}" = var ] && names="$names${EXAMPLE_NAME[$i]} "
  done

  parse_env_file "$1" "$names" || {
    log_error " Close the quote, then run this again. ${DIM}$1${RESET} is unchanged."
    return 1
  }
  ENV_TYPE=("${PARSED_TYPE[@]}")
  ENV_NAME=("${PARSED_NAME[@]}")
  ENV_TEXT=("${PARSED_TEXT[@]}")
  ENV_LINE=("${PARSED_LINE[@]}")
}

# Set ENV_INDEX to the last NAME=value entry for the variable in the env file, the one that dotenv readers use
find_env_var() {
  local var="$1"

  for ((ENV_INDEX = ${#ENV_TYPE[@]} - 1; ENV_INDEX >= 0; ENV_INDEX--)); do
    [ "${ENV_TYPE[$ENV_INDEX]}" = var ] && [ "${ENV_NAME[$ENV_INDEX]}" = "$var" ] && return 0
  done
  return 1
}

# Succeed when a later NAME=value entry sets the same variable as this entry of the env file, and set ENV_INDEX to it
is_overridden() {
  local index="$1"

  [ -n "${ENV_NAME[$index]}" ] && find_env_var "${ENV_NAME[$index]}" && [ "$ENV_INDEX" -gt "$index" ]
}

# Set ENV_INDEX to the last entry that sets the variable, NAME=value or not, the one that dotenv readers use
find_env_assignment() {
  local var="$1"

  for ((ENV_INDEX = ${#ENV_TYPE[@]} - 1; ENV_INDEX >= 0; ENV_INDEX--)); do
    [ "${ENV_NAME[$ENV_INDEX]}" = "$var" ] && return 0
  done
  return 1
}

example_has_var() {
  local var="$1"
  local i

  for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
    [ "${EXAMPLE_TYPE[$i]}" = var ] && [ "${EXAMPLE_NAME[$i]}" = "$var" ] && return 0
  done
  return 1
}

example_has_line() {
  local text="$1"
  local i

  for ((i = 0; i < ${#EXAMPLE_TEXT[@]}; i++)); do
    [ "${EXAMPLE_TEXT[$i]}" = "$text" ] && return 0
  done
  return 1
}

# Succeed when an entry of the env file sets its variable to nothing
is_blank_value() {
  is_empty_value "${ENV_TEXT[$1]#*=}"
}

# Succeed when this entry of the env file leaves its variable empty: it sets nothing, and no later entry sets more
is_left_empty() {
  local index="$1"

  [ -n "${ENV_NAME[$index]}" ] && is_blank_value "$index" && find_env_assignment "${ENV_NAME[$index]}" &&
    [ "$ENV_INDEX" -eq "$index" ]
}

warn_empty_env_only_var() {
  log_warning "  $1 is empty and not in $3, so a merge cannot fill it. Set a value or remove it from $2."
}

# Succeed when a variable in the example file has no NAME=value line in the env file, or is empty there. Read both
# files first.
needs_merge() {
  local i

  for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
    [ "${EXAMPLE_TYPE[$i]}" = var ] || continue
    find_env_var "${EXAMPLE_NAME[$i]}" || return 0
    find_env_assignment "${EXAMPLE_NAME[$i]}"
    is_blank_value "$ENV_INDEX" && return 0
  done
  return 1
}

#
# Check if .env file exists, if not, create it from .env.example
#
check_env_exists() {
  local env_file="$1"
  local example_file

  example_file=$(get_example_file "$env_file")

  if [ -L "$env_file" ] && [ ! -e "$env_file" ]; then
    log_error "${DIM}$env_file${RESET} is a symlink to a missing file"
    log_error " Remove the link or create the file it points to, then run this again."
    exit 1
  fi

  if [ -e "$env_file" ] && [ ! -f "$env_file" ]; then
    log_error "${DIM}$env_file${RESET} exists but is not a regular file"
    log_error " Remove or rename it, then run this again."
    exit 1
  fi

  if [ ! -f "$env_file" ]; then
    if [ -f "$example_file" ]; then
      log_dim " Creating $env_file from $example_file..."
      if ! cp "$example_file" "$env_file"; then
        log_error "Failed to create ${DIM}$env_file${RESET} from ${DIM}$example_file${RESET}"
        exit 1
      fi
      log_dim " ${GREEN}✓${RESET} $env_file created successfully"
    else
      log_error "${DIM}$example_file${RESET} not found. Cannot create ${WHITE}${DIM}$env_file${RESET}"
      log "Please add ${DIM}.env.example${RESET} file with all required environment variables"
      exit 1
    fi
  else
    log_dim " ${GREEN}✓${RESET} ${DIM}$env_file${RESET} file already exists"
  fi
}

#
# Check for missing environment variables in .env file compared to .env.example
#
check_env_vars() {
  local env_file="$1"
  local example_file
  local missing_vars=""
  local var
  local i

  example_file=$(get_example_file "$env_file")

  if [ -f "$env_file" ]; then
    log_verbose " Checking if all environment variables are set..."

    if [ -f "$example_file" ]; then
      read_example_file "$example_file" || return 1
      read_env_file "$env_file" || return 1

      for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
        var="${EXAMPLE_NAME[$i]}"
        [ "${EXAMPLE_TYPE[$i]}" = var ] || continue
        find_env_var "$var" || missing_vars="$missing_vars $var"
      done

      # Check if there are any missing variables
      if [ -n "$missing_vars" ]; then
        log_indent log_warning " The following environment variables are missing, add them to your ${WHITE}${DIM}$env_file${YELLOW} file:"
        for var in $missing_vars; do
          log_indent log_warning " - $var"
        done

        # Ask user if they want to create a merged file
        log " " # Insert a blank line for readability
        log "Would you like to create a merged file with missing variables from ${DIM}$example_file${RESET} ?"
        log_dim "This will create $env_file.new with your existing values plus missing variables."
        read -p "Create merged file? (y/N): " -n 1 -r
        echo
        if [[ $REPLY =~ ^[Yy]$ ]]; then
          log_verbose "Creating merged file..."
          merge_env_files "$env_file"
          return $?
        else
          log_dim "Skipping merge. Please add the missing variables manually"
          return 1
        fi
      else
        log_dim " ${GREEN}✓${RESET} All required environment variables keys found"
        return 0
      fi
    else
      log_error "${DIM}$example_file${RESET} not found. Cannot compare for missing environment variables"
      return 1
    fi
  else
    log_error "${DIM}$env_file${RESET} file not found. Cannot check for missing environment variables"
    return 1
  fi
}

#
# Check for empty environment variables values
#
check_env_values() {
  local env_file="$1"
  local empty_vars=""
  local var
  local example_file
  local i

  example_file=$(get_example_file "$env_file")

  log_verbose " Checking if all environment variables have values..."

  read_env_file "$env_file" || return 1

  for ((i = 0; i < ${#ENV_TYPE[@]}; i++)); do
    is_left_empty "$i" && empty_vars="$empty_vars ${ENV_NAME[$i]}"
  done

  if [ -n "$empty_vars" ]; then
    log_warning " The following environment variables are empty in ${DIM}$env_file${RESET}${YELLOW} file:"
    for var in $empty_vars; do
      log_warning "  - $var"
    done

    if [ -f "$example_file" ]; then
      # Offer to merge values from .env.example (preserves any existing values the user has set)
      log
      log_info "Would you like to fill empty variables with values from ${DIM}$example_file${RESET}${BLUE}?"
      log_info "This will create ${DIM}$env_file.new${RESET}${BLUE} — your existing values will not be overwritten."
      read -p "Create merged file? (y/N/i=ignore): " -n 1 -r
      echo
      if [[ $REPLY =~ ^[Yy]$ ]]; then
        log_verbose "Creating merged file..."
        merge_env_files "$env_file"
        return $?
      elif [[ $REPLY =~ ^[Ii]$ ]]; then
        log_dim "Ignoring empty environment variables and continuing"
        return 0
      else
        log_dim "Skipping merge. Please add values for the empty variables manually"
        log_error "Can not continue with empty values in $env_file file."
        return 1
      fi
    else
      log_error "Can not continue with empty values in $env_file file."
      return 1
    fi
  else
    log_dim " ${GREEN}✓${RESET} All required environment variables have values"
    return 0
  fi
}

#
# Bring the env file up to date without asking, for --merge. Creates a missing file, and leaves a file as it is when
# every variable has a NAME=value line and none is empty.
#
update_env_file() {
  local env_file="$1"
  local example_file
  local i

  example_file=$(get_example_file "$env_file")

  if [ ! -f "$env_file" ]; then
    check_example_empty_values "$example_file" || return 1
    check_env_exists "$env_file"
    return 0
  fi

  if [ -f "$example_file" ]; then
    check_example_empty_values "$example_file" || return 1
    read_env_file "$env_file" || return 1
    if ! needs_merge; then
      for ((i = 0; i < ${#ENV_TYPE[@]}; i++)); do
        is_left_empty "$i" && ! example_has_var "${ENV_NAME[$i]}" &&
          warn_empty_env_only_var "${ENV_NAME[$i]}" "$env_file" "$example_file"
      done
      log_dim " ${GREEN}✓${RESET} $env_file has a value for every variable in $example_file, so it is unchanged"
      return 0
    fi
  fi

  merge_env_files "$env_file"
}

#
# Smart merge existing .env with .env.example preserving comments and formatting. Returns 1 when the user keeps the
# incomplete .env, so that the check fails.
#
merge_env_files() {
  local env_file="$1"
  local example_file
  local output_file="${env_file}.new"
  local var
  local out_line
  local lost_comment
  local write_failed=false
  local i

  example_file=$(get_example_file "$env_file")

  # Protection: Never overwrite .env.example
  if [ "$env_file" = ".env.example" ] || [ "$env_file" = "$example_file" ]; then
    log_error "Cannot merge .env.example file - this would overwrite the template."
    log_error " Please specify a different target file (e.g., .env)."
    return 1
  fi

  if [ ! -f "$env_file" ]; then
    log_error "${DIM}$env_file${RESET} not found. Cannot merge files."
    return 1
  fi

  if [ ! -f "$example_file" ]; then
    log_error "${DIM}$example_file${RESET} not found. Cannot merge files."
    return 1
  fi

  check_example_empty_values "$example_file" || return 1

  read_env_file "$env_file" || return 1

  log_dim " Smart merging $env_file with $example_file..."
  log_dim " Output will be written to $output_file"
  log_dim " Preserving comments, blank lines, and formatting..."

  if [ -L "$output_file" ]; then
    log_error "${DIM}$output_file${RESET} is a symlink, and the merge would overwrite the file it points to"
    log_error " Remove the link, then run this again. ${DIM}$env_file${RESET} is unchanged."
    return 1
  fi

  # Clear output file
  if ! : >"$output_file"; then
    log_error "Could not create ${DIM}$output_file${RESET}"
    log_error " ${DIM}$env_file${RESET} is unchanged."
    return 1
  fi

  # Write the entries of .env.example, taking the value from .env where it has one
  for ((i = 0; i < ${#EXAMPLE_TYPE[@]}; i++)); do
    out_line="${EXAMPLE_TEXT[$i]}"

    if [ "${EXAMPLE_TYPE[$i]}" = var ]; then
      var="${EXAMPLE_NAME[$i]}"
      if ! find_env_assignment "$var"; then
        log_dim "  ${RED}+${RESET} $var ${DIM}(missing from $env_file, using the value from $example_file)"
      elif is_blank_value "$ENV_INDEX"; then
        lost_comment=""
        [[ "${ENV_TEXT[$ENV_INDEX]#*=}" == *"#"* ]] && lost_comment=", not keeping the comment on line ${ENV_LINE[$ENV_INDEX]}"
        log_dim "  ${YELLOW}~${RESET} $var ${DIM}(empty in $env_file, using the value from $example_file$lost_comment)"
      elif find_env_var "$var" && ! is_blank_value "$ENV_INDEX"; then
        log_dim "  ${GREEN}✓${RESET} $var ${DIM}(using the value from $env_file)"
        out_line="${ENV_TEXT[$ENV_INDEX]}"
      else
        find_env_assignment "$var"
        log_dim "  ${YELLOW}?${RESET} $var ${DIM}(line ${ENV_LINE[$ENV_INDEX]} of $env_file is not NAME=value, so it goes at the end and counts)"
      fi
    fi

    printf '%s\n' "$out_line" >>"$output_file" || {
      write_failed=true
      break
    }
  done

  # Only the last value of a repeated variable is written above
  for ((i = 0; i < ${#ENV_TYPE[@]}; i++)); do
    if [ "${ENV_TYPE[$i]}" != var ] || ! example_has_var "${ENV_NAME[$i]}"; then
      continue
    fi
    # A later empty line of the other form overrides it too: the example's value is written, not this one
    if is_overridden "$i" ||
      { find_env_assignment "${ENV_NAME[$i]}" && [ "$ENV_INDEX" -gt "$i" ] && is_blank_value "$ENV_INDEX"; }; then
      log_overridden "$i"
    fi
  done

  if [ "$write_failed" = false ]; then
    append_env_only_vars "$env_file" "$example_file" "$output_file" || write_failed=true
  fi

  if [ "$write_failed" = false ]; then
    append_unread_lines "$env_file" "$example_file" "$output_file" || write_failed=true
  fi

  if [ "$write_failed" = true ]; then
    log_error "Could not write the merged result to ${DIM}$output_file${RESET}"
    log_error " ${DIM}$env_file${RESET} is unchanged. ${DIM}$output_file${RESET} is incomplete."
    return 1
  fi

  log "${GREEN}✓${RESET} Smart merge completed. New file created ${DIM}$output_file"

  # If in merge mode, automatically replace the original file
  if [ "$MERGE_MODE" = true ]; then
    replace_env_with_merged "$env_file" "$output_file" || return 1
    log_dim " ${GREEN}✓${RESET} Successfully replaced $env_file with merged version."
  else
    require_backup_lib "$env_file" "$output_file" || return 1
    # Ask user if they want to replace the original file
    log
    log_info "Would you like to replace ${DIM}$env_file${RESET}${BLUE} with the merged version?"
    log_info "This will create a backup of your current ${DIM}$env_file${RESET}${BLUE} as ${DIM}${env_file}.bak.<timestamp>${RESET}"
    read -p "Replace $env_file with merged version? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
      replace_env_with_merged "$env_file" "$output_file" || return 1
      log_dim " ${GREEN}✓${RESET} Successfully replaced $env_file with merged version."
    else
      log_error "${DIM}$env_file${RESET} is unchanged and still incomplete"
      log_error " The merged version is in ${DIM}$output_file${RESET}."
      return 1
    fi
  fi
  return 0
}

#
# Append the variables that are in the env file but not in the example file to the merged output file, under one
# comment. Copies their lines as they are and logs names only, because the values can be secrets. Read both files
# first. Returns 1 when a write fails.
#
append_env_only_vars() {
  local env_file="$1"
  local example_file="$2"
  local output_file="$3"
  local header_written=false
  local var
  local i

  for ((i = 0; i < ${#ENV_TYPE[@]}; i++)); do
    [ "${ENV_TYPE[$i]}" = var ] || continue
    var="${ENV_NAME[$i]}"
    example_has_var "$var" && continue

    if is_left_empty "$i"; then
      warn_empty_env_only_var "$var" "$env_file" "$example_file"
    else
      log_dim "  ${GREEN}✓${RESET} $var ${DIM}(only in $env_file, keeping it)"
    fi
    if [ "$header_written" = false ]; then
      printf '\n# Not in %s\n' "$(basename "$example_file")" >>"$output_file" || return 1
      header_written=true
    fi
    printf '%s\n' "${ENV_TEXT[$i]}" >>"$output_file" || return 1
  done

  return 0
}

# Say that a line of the env file is left out, after is_overridden has found the later one
log_overridden() {
  local index="$1"

  log_dim "  ${YELLOW}-${RESET} ${ENV_NAME[$index]} ${DIM}(line ${ENV_LINE[$index]} is overridden by line ${ENV_LINE[$ENV_INDEX]}, leaving it out)"
}

#
# Append the lines of the env file that are not NAME=value to the merged output file, so that a setting such as
# "NAME = value" is not lost. They go last, so they still count over the example's value. A line that a later
# NAME=value overrides is left out, because moving it last would bring its value back. So is every one of a variable
# in the example file that .env leaves empty, which would empty or undo the value written above. Logs names and line
# numbers, never the line. Read both files first. Returns 1 when a write fails.
#
append_unread_lines() {
  local env_file="$1"
  local example_file="$2"
  local output_file="$3"
  local header_written=false
  local i

  for ((i = 0; i < ${#ENV_TYPE[@]}; i++)); do
    [ "${ENV_TYPE[$i]}" = other ] || continue
    example_has_line "${ENV_TEXT[$i]}" && continue
    if is_overridden "$i"; then
      log_overridden "$i"
      continue
    fi
    if example_has_var "${ENV_NAME[$i]}" && find_env_assignment "${ENV_NAME[$i]}" && is_blank_value "$ENV_INDEX"; then
      if [ "$ENV_INDEX" -eq "$i" ]; then
        log_dim "  ${YELLOW}-${RESET} ${ENV_NAME[$i]} ${DIM}(line ${ENV_LINE[$i]} is empty, leaving it out)"
      else
        log_dim "  ${YELLOW}-${RESET} ${ENV_NAME[$i]} ${DIM}(line ${ENV_LINE[$ENV_INDEX]} empties it, leaving line ${ENV_LINE[$i]} out)"
      fi
      continue
    fi

    if is_left_empty "$i" && ! example_has_var "${ENV_NAME[$i]}"; then
      warn_empty_env_only_var "${ENV_NAME[$i]}" "$env_file" "$example_file"
    fi
    log_dim "  ${YELLOW}?${RESET} line ${ENV_LINE[$i]} ${DIM}(not NAME=value in $env_file, keeping it)"
    if [ "$header_written" = false ]; then
      printf '\n# Lines that are not NAME=value\n' >>"$output_file" || return 1
      header_written=true
    fi
    printf '%s\n' "${ENV_TEXT[$i]}" >>"$output_file" || return 1
  done

  return 0
}

#
# Back up the env file, then replace it with the merged output file. Keeps the output file when the backup
# or the copy fails.
#
replace_env_with_merged() {
  local env_file="$1"
  local output_file="$2"

  require_backup_lib "$env_file" "$output_file" || return 1

  log_verbose "Creating backup of ${DIM}$env_file${RESET} as ${DIM}${env_file}.bak.<timestamp>${RESET}..."
  if ! create_verified_backup "$env_file"; then
    log_error "Could not create a verified backup of ${DIM}$env_file${RESET}"
    log_error " ${DIM}$env_file${RESET} is unchanged. The merged result is in ${DIM}$output_file${RESET}."
    return 1
  fi

  log_verbose "Replacing ${DIM}$env_file${RESET} with merged version..."
  if ! cp "$output_file" "$env_file"; then
    log_error "Could not copy ${DIM}$output_file${RESET} over ${DIM}$env_file${RESET}"
    log_error " ${DIM}$env_file${RESET} may be incomplete. The merged result is still in ${DIM}$output_file${RESET}."
    log_error " Restore the previous version from ${DIM}$LAST_BACKUP_PATH${RESET} if needed."
    return 1
  fi

  rm -f "$output_file"
  log_verbose "Backup saved as ${DIM}${LAST_BACKUP_PATH}${RESET}"
  return 0
}

# -----------------------------------------------------------------------------------------------------------
# Script entry point
# -----------------------------------------------------------------------------------------------------------
main "$@"
