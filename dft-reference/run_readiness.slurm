#!/bin/bash
set -eo pipefail
printf 'STAGE_0_SCRIPT_ENTERED\n'
mode=${1:-preflight}
if [[ "$mode" != preflight && "$mode" != run ]]; then
    printf 'Use preflight or run\n' >&2
    exit 2
fi
configuration=${2:-environment.sh}
test -f "$configuration"
source "$configuration"
test -f "$MODULE_INIT"
source "$MODULE_INIT"
type module >/dev/null
printf 'STAGE_1_MODULE_DEFINED\n'
module load "$QE_MODULE_NAME"
export SLURM_EXPORT_ENV=ALL
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export QE_EXECUTABLE QE_EXPECTED_SHA256
test -x "$QE_EXECUTABLE"
actual_hash=$(sha256sum "$QE_EXECUTABLE" | cut -d ' ' -f 1)
test "$actual_hash" = "$QE_EXPECTED_SHA256"
printf 'STAGE_2_BINARY_HASH_VERIFIED\n'
libraries=$(ldd "$QE_EXECUTABLE")
if [[ "$libraries" == *'not found'* ]]; then
    printf 'Unresolved shared library\n' >&2
    exit 3
fi
command -v mpirun
/usr/bin/python3 --version
printf 'STAGE_3_DEPENDENCIES_RESOLVED\n'
if [[ "$mode" == preflight ]]; then
    printf 'PREFLIGHT_ONLY_NO_QE_NO_MPI_NO_SCHEDULER\n'
    exit 0
fi
test -n "$SLURM_JOB_ID"
test "$SLURM_NTASKS" = 4
test ! -e results.json
export TMPDIR="$PWD/tmp"
mkdir -p "$TMPDIR"
module -t list > modules.txt 2>&1
printf 'STAGE_4_ENTERING_BOUNDED_WORKER\n'
timeout --kill-after=10 840 /usr/bin/python3 -B source/run_readiness.py
