#!/usr/bin/env bash
# pre-push: refuse a push that holds a commit whose author or committer email is not a GitHub noreply address.
# Why: local main keeps the private history (my real email); GitHub gets only fresh noreply commits from the
# release branch. A plain push of main is refused by git (no shared history), but a forced one would publish it.
# Only the commits the remote does not have yet are read. Bypass on purpose: git push --no-verify.
set -euo pipefail
zero=0000000000000000000000000000000000000000
bad=""
while read -r _local_ref local_sha _remote_ref remote_sha; do
  [ "$local_sha" = "$zero" ] && continue                      # a branch delete sends no commits
  if [ "$remote_sha" = "$zero" ] || ! git cat-file -e "$remote_sha^{commit}" 2>/dev/null; then
    range=("$local_sha")                                       # new branch, or remote tip unknown here: read all
  else
    range=("$local_sha" "^$remote_sha")
  fi
  while read -r sha ae ce; do
    for e in "$ae" "$ce"; do
      case "$e" in *@users.noreply.github.com) ;; *) bad+="  ${sha:0:7} $e"$'\n' ;; esac
    done
  done < <(git log --format='%H %ae %ce' "${range[@]}")
done
if [ -n "$bad" ]; then
  printf 'BLOCKED: this push holds commits with a non-noreply email:\n%sPush the release branch (fresh noreply commit) instead.\n' "$bad" >&2
  exit 1
fi
