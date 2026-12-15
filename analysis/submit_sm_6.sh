#!/bin/bash
set -euo pipefail


#set numerical thread limits
export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1

#run workflow using slurm executor
snakemake --executor slurm --jobs 1 --local-cores 2 \
    --default-resources \
        slurm_account=course8 \
        slurm_partition=standard \
    --slurm-logdir logs/slurm \
    --slurm-keep-successful-logs