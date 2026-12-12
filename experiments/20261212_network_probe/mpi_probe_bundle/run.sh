#!/bin/bash
set -euo pipefail
cd "${SLURM_SUBMIT_DIR:?missing_submission_directory}"
test "${SLURM_NTASKS:-}" = "8"
test ! -e probe_started.txt
date -Is > probe_started.txt
trap 'rc=$?; printf "%s\n" "$rc" > probe_exit_code.txt; date -Is > probe_finished.txt' EXIT
source environment.sh
source "$MODULE_INIT"
type module >/dev/null
module load "$MPI_MODULE_NAME"
export SLURM_EXPORT_ENV=ALL OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
ulimit -c 0
module -t list > modules.txt 2>&1
hostname > hostname.txt
printf '%s\n' "$SLURM_JOB_ID" > job_id.txt
env | grep -E '^(SLURM_|I_MPI_|OMP_|MKL_|PATH=|LD_LIBRARY_PATH=)' | sort > launch_environment.txt
printf 'NON_MPI_BEGIN\n'
timeout --signal=TERM --kill-after=5 20 mpirun -np 8 /bin/hostname > non_mpi.out 2> non_mpi.err
[ "$(wc -l < non_mpi.out)" -eq 8 ]
printf 'COMPILE_BEGIN\n'
command -v mpicc > compiler.txt
timeout --signal=TERM --kill-after=5 60 mpicc -O0 -g -Wall -Wextra mpi_smoke.c -o mpi_smoke > compile.out 2> compile.err
sha256sum mpi_smoke > executable.sha256
ldd mpi_smoke > mpi_ldd.txt
if grep -q 'not found' mpi_ldd.txt; then exit 31; fi
printf 'MPI_BEGIN\n'
timeout --signal=TERM --kill-after=5 90 mpirun -np 8 ./mpi_smoke > mpi_smoke.out 2> mpi_smoke.err
/usr/bin/python3 - <<'PY'
import pathlib, re
text = pathlib.Path('mpi_smoke.out').read_text(encoding='utf-8', errors='replace')
ranks = re.findall(r'^MPI_SMOKE_FINALIZE_OK rank=(\d+) size=8 sum=36$', text, re.MULTILINE)
assert len(ranks) == 8 and set(map(int, ranks)) == set(range(8)), ranks
assert text.count('MPI_SMOKE_PASS ranks=8 sum=36') == 1
print('EIGHT_RANKS_FINALIZED_ALLREDUCE36_PASS')
PY
printf 'MPI_PROBE_PASS_NOT_QE_NOT_SCIENTIFIC_VALIDATION\n'
