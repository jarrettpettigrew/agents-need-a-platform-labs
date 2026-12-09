# Sourced by up.sh and doctor.sh. Sets RT (default docker) and runtime_note.
# Checks the binary on PATH only; never touches a socket path. No auto-fallback.
RT="${KIND_EXPERIMENTAL_PROVIDER:-docker}"
detect_runtime() { command -v "$RT" >/dev/null 2>&1; }
# Prints the one-line untested note when RT is not docker.
runtime_note() {
  [ "$RT" = docker ] || echo "note: KIND_EXPERIMENTAL_PROVIDER=$RT is untested here; the labs are tested on Docker."
}
