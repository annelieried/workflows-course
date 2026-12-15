#!/bin/bash
set -euo pipefail


#set numerical thread limits
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1

#run snakemake using a slurm profile (yaml)
snakemake --profile profiles/slurm/task8.yaml