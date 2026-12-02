#!/usr/bin/env bash
#SBATCH --job-name=CuMLIP_tool_v1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=4G
#SBATCH --time=00:10:00
set -eu
: "${A4M_REQUEST:?Set the absolute request.json path}"
: "${A4M_MODEL:?Set the audited converted model path}"
: "${A4M_OUTPUT:?Set a fresh output directory}"
: "${A4M_PYTHON:?Set the existing legacy simulation Python}"
: "${A4M_WORKER:?Set the absolute cu_worker.py path}"
export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 PYTHONUNBUFFERED=1
unset PYTHONPATH
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2 MKL_NUM_THREADS=2
export TF_NUM_INTRAOP_THREADS=2 TF_NUM_INTEROP_THREADS=1 CUDA_VISIBLE_DEVICES=-1
test ! -e "$A4M_OUTPUT"
timeout --signal=TERM --kill-after=10s 580s "$A4M_PYTHON" -B "$A4M_WORKER" --request "$A4M_REQUEST" --model "$A4M_MODEL" --output "$A4M_OUTPUT"
