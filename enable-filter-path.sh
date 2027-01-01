#!/bin/sh
# Source from Bash or Zsh; affects only this shell and inherited child processes.
# No startup files or existing CLI executables are changed.
if [ -n "${BASH_VERSION:-}" ]; then
    if [ "${BASH_SOURCE[0]}" = "$0" ]; then
        printf '%s\n' 'Source this file: . /path/to/ai-privacy-filter/enable-filter-path.sh [--cross-provider|--isolated] [--quiet]' >&2
        exit 2
    fi
elif [ -n "${ZSH_VERSION:-}" ]; then
    case "$ZSH_EVAL_CONTEXT" in
        *:file) ;;
        *) printf '%s\n' 'Source this file: . /path/to/ai-privacy-filter/enable-filter-path.sh [--cross-provider|--isolated] [--quiet]' >&2; exit 2 ;;
    esac
else
    printf '%s\n' 'Source this script from Bash or Zsh.' >&2
    return 2 2>/dev/null || exit 2
fi
_aipf_enable_path() {
    local script="$1" base shim next_path cmd found previous_path="$PATH" previous_shim="${AI_PRIVACY_FILTER_SHIM_DIR:-}" previous_set="${AI_PRIVACY_FILTER_SHIM_DIR+x}" shadowed=0 cross_provider=0 quiet=0
    shift
    case "$#:${1:-}:${2:-}" in
        0::|1:--isolated:) ;;
        1:--cross-provider:) cross_provider=1 ;;
        1:--quiet:|2:--isolated:--quiet|2:--quiet:--isolated) quiet=1 ;;
        2:--cross-provider:--quiet|2:--quiet:--cross-provider) cross_provider=1; quiet=1 ;;
        *) printf '%s\n' 'Usage: source enable-filter-path.sh [--cross-provider|--isolated] [--quiet]' >&2; return 2 ;;
    esac
    base=$(CDPATH= cd -- "$(dirname -- "$script")" && pwd -P) || return 1
    shim=$(python3 "$base/scripts/path_shims.py" prepare "$base") || return 1
    next_path=$(python3 "$base/scripts/path_shims.py" prepend "$shim") || return 1
    export PATH="$next_path" || return 1
    if ! export AI_PRIVACY_FILTER_SHIM_DIR="$shim"; then
        export PATH="$previous_path"
        hash -r 2>/dev/null || true
        return 1
    fi
    hash -r 2>/dev/null || true
    for cmd in claude codex agy claude0 codex0 agy0 antigravity0; do
        found=$(command -v "$cmd" 2>/dev/null) || found=''
        if [ "$found" != "$shim/$cmd" ]; then
            printf '%s\n' "Refusing partial PATH activation: $cmd is shadowed by an alias or function. Check command -v $cmd and remove the shadowing definition first." >&2
            shadowed=1
        fi
    done
    # Change provider scope only after successful, complete PATH activation.
    if [ "$shadowed" -eq 0 ]; then
        if [ "$cross_provider" -eq 1 ]; then
            export AI_PRIVACY_FILTER_CROSS_PROVIDER=1 || shadowed=1
        else
            unset AI_PRIVACY_FILTER_CROSS_PROVIDER || shadowed=1
        fi
    fi
    if [ "$shadowed" -ne 0 ]; then
        export PATH="$previous_path"
        if [ -n "$previous_set" ]; then
            export AI_PRIVACY_FILTER_SHIM_DIR="$previous_shim"
        else
            unset AI_PRIVACY_FILTER_SHIM_DIR
        fi
        hash -r 2>/dev/null || true
        return 1
    fi
    if [ "$quiet" -eq 0 ] && [ "$cross_provider" -eq 1 ]; then
        printf '%s\n' 'Cross-provider opt-in: all three providers’ ordinary model/API endpoints may be reachable within a single verified parent scope; telemetry remains blocked.' >&2
    fi
    if [ "$quiet" -eq 0 ]; then
        printf '%s\n' 'AI Privacy Filter PATH enabled for this shell and child processes.'
    fi
}
if [ -n "${BASH_VERSION:-}" ]; then
    if _aipf_enable_path "${BASH_SOURCE[0]}" "$@"; then unset -f _aipf_enable_path; else unset -f _aipf_enable_path; return 1; fi
else
    if _aipf_enable_path "${(%):-%x}" "$@"; then unset -f _aipf_enable_path; else unset -f _aipf_enable_path; return 1; fi
fi
