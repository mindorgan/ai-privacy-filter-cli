#!/bin/sh
# Source from Bash or Zsh to remove generated shims from the current PATH.
if [ -n "${BASH_VERSION:-}" ]; then
    if [ "${BASH_SOURCE[0]}" = "$0" ]; then
        printf '%s\n' 'Source this file: . /path/to/ai-privacy-filter/disable-filter-path.sh [--]' >&2
        exit 2
    fi
elif [ -n "${ZSH_VERSION:-}" ]; then
    case "$ZSH_EVAL_CONTEXT" in
        *:file) ;;
        *) printf '%s\n' 'Source this file: . /path/to/ai-privacy-filter/disable-filter-path.sh [--]' >&2; exit 2 ;;
    esac
else
    printf '%s\n' 'Source this script from Bash or Zsh.' >&2
    return 2 2>/dev/null || exit 2
fi
_aipf_disable_path() {
    local script="$1" base next_path previous_path="$PATH" previous_shim="${AI_PRIVACY_FILTER_SHIM_DIR:-}" previous_set="${AI_PRIVACY_FILTER_SHIM_DIR+x}"
    shift
    case "$#:${1:-}" in
        0:|1:--) ;;
        *) printf '%s\n' 'Usage: source disable-filter-path.sh [--]' >&2; return 2 ;;
    esac
    base=$(CDPATH= cd -- "$(dirname -- "$script")" && pwd -P) || return 1
    next_path=$(python3 "$base/scripts/path_shims.py" remove) || return 1
    export PATH="$next_path" || return 1
    if ! unset AI_PRIVACY_FILTER_SHIM_DIR; then
        export PATH="$previous_path"
        hash -r 2>/dev/null || true
        return 1
    fi
    if ! unset AI_PRIVACY_FILTER_CROSS_PROVIDER; then
        export PATH="$previous_path"
        if [ -n "$previous_set" ]; then export AI_PRIVACY_FILTER_SHIM_DIR="$previous_shim"; fi
        hash -r 2>/dev/null || true
        return 1
    fi
    hash -r 2>/dev/null || true
    printf '%s\n' 'AI Privacy Filter PATH disabled for this shell.'
}
if [ -n "${BASH_VERSION:-}" ]; then
    if _aipf_disable_path "${BASH_SOURCE[0]}" "$@"; then unset -f _aipf_disable_path; else unset -f _aipf_disable_path; return 1; fi
else
    if _aipf_disable_path "${(%):-%x}" "$@"; then unset -f _aipf_disable_path; else unset -f _aipf_disable_path; return 1; fi
fi
