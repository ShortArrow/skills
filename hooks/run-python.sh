#!/usr/bin/env bash
# Starts a hook's Python script with the first interpreter that runs: python3, then python.
#
#   run-python.sh [--refuse-when-broken] <script.py> [args...]
#   run-python.sh --which        prints the interpreter's path, or nothing
#
# A Linux machine may have python3 and no python, and on Windows the python3 on
# PATH may be the Store stub that only prints a message. So the first of python3
# and python found outside the Store folder (WindowsApps) is taken as it is; only
# when both are in that folder, or absent, is each tried with a one-line program
# and kept if it runs as Python 3. A trial run costs a process on every hook, which
# on Windows came to most of a second.
#
# With no interpreter, a hook gives no verdict and exits 0, as it does when its
# script is missing. With --refuse-when-broken, for a guard whose silence would let
# everything through, the PreToolUse call is refused with the reason instead when
# there is no interpreter, the script is missing, or the script ends with a status
# other than 0; the script's own verdict, or its silence on success, passes through.
set -u

refuse() {
  printf '%s\n' "{\"hookSpecificOutput\":{\"hookEventName\":\"PreToolUse\",\"permissionDecision\":\"deny\",\"permissionDecisionReason\":\"attack-guard 自体が壊れていて、このコマンドを確かめられない（$1）。確かめずに通すことはしない。ユーザーに伝えて、直すか外してもらう。外すには、ユーザーが自分の端末で ! claude plugin disable attack-guard@shortarrow-skills を打ち、/reload-plugins で読み直す。\"}}"
}

pick() {
  local p path
  for p in python3 python; do
    path=$(command -v "$p" 2>/dev/null) || continue
    case "$path" in
      */[Ww]indows[Aa]pps/*) continue ;;
    esac
    printf '%s' "$path"
    return 0
  done
  for p in python3 python; do
    path=$(command -v "$p" 2>/dev/null) || continue
    if "$path" -c 'import sys; sys.exit(sys.version_info[0] != 3)' </dev/null >/dev/null 2>&1; then
      printf '%s' "$path"
      return 0
    fi
  done
  return 1
}

if [ "${1-}" = --which ]; then
  pick
  exit 0
fi

guard=0
if [ "${1-}" = --refuse-when-broken ]; then
  guard=1
  shift
fi

if ! python=$(pick); then
  [ "$guard" = 1 ] && refuse 'python3 も python も Python 3 として動かない。Python 3 を入れるか PATH に置く'
  exit 0
fi
[ "$guard" = 1 ] || exec "$python" "$@"

if [ ! -f "${1-}" ]; then
  refuse "$(basename -- "${1-script}") が見つからない。claude plugin update で入れ直す"
  exit 0
fi
verdict=$("$python" "$@")
status=$?
if [ "$status" != 0 ]; then
  refuse "$(basename -- "$1") が終了コード $status で終わった"
  exit 0
fi
[ -z "$verdict" ] || printf '%s\n' "$verdict"
exit 0
