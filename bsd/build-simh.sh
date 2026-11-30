#!/bin/bash
#
# Fetches Open SIMH at a commit into SOURCE_DIR, unless it is already checked
# out there, builds its pdp11 and copies it to BINARY.
#
# Usage: build-simh.sh COMMIT SOURCE_DIR BINARY

set -o errexit
set -o nounset
set -o pipefail

if [[ "$#" -ne 3 ]]; then
  echo "usage: $0 COMMIT SOURCE_DIR BINARY" >&2
  exit 2
fi

readonly URL="https://github.com/open-simh/simh.git"
readonly COMMIT="$1"
readonly SOURCE_DIR="$2"
readonly BINARY="$3"

fetch() {
  if [[ -d "${SOURCE_DIR}/.git" ]] \
    && [[ "$(git -C "${SOURCE_DIR}" rev-parse HEAD)" == "${COMMIT}" ]]; then
    return
  fi

  rm -rf "${SOURCE_DIR}"
  git init --quiet "${SOURCE_DIR}"
  git -C "${SOURCE_DIR}" fetch --quiet --depth 1 "${URL}" "${COMMIT}"
  git -C "${SOURCE_DIR}" checkout --quiet FETCH_HEAD
}

main() {
  fetch
  make -C "${SOURCE_DIR}" pdp11
  mkdir -p "$(dirname "${BINARY}")"
  cp "${SOURCE_DIR}/BIN/pdp11" "${BINARY}"
}

main "$@"
