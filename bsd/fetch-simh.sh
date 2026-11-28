#!/bin/bash
#
# Fetches Open SIMH at a commit into DIR, unless DIR already has it checked
# out.
#
# Usage: fetch-simh.sh COMMIT DIR

set -o errexit
set -o nounset
set -o pipefail

if [[ "$#" -ne 2 ]]; then
  echo "usage: $0 COMMIT DIR" >&2
  exit 2
fi

readonly URL="https://github.com/open-simh/simh.git"
readonly COMMIT="$1"
readonly DIR="$2"

main() {
  if [[ -d "${DIR}/.git" ]] \
    && [[ "$(git -C "${DIR}" rev-parse HEAD)" == "${COMMIT}" ]]; then
    exit 0
  fi

  rm -rf "${DIR}"
  git init --quiet "${DIR}"
  git -C "${DIR}" fetch --quiet --depth 1 "${URL}" "${COMMIT}"
  git -C "${DIR}" checkout --quiet FETCH_HEAD
}

main "$@"
