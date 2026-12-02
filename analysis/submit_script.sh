#!/bin/bash
set -euo pipefail

# Work from the directory containing this launcher.
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"

# Capture the activated environment's Python interpreter.
python_bin="$(command -v python3)"

export OMP_NUM_THREADS=1
export OPENBLAS_NUM_THREADS=1
export MKL_NUM_THREADS=1

# Add --partition=YOUR_COURSE_PARTITION here if required.
common=(
    --nodes=1
    --ntasks=1
    --cpus-per-task=1
    --mem=4G
    --time=00:15:00
    --export=ALL
    --chdir="$PWD"
)

compare_job=$(
    sbatch --parsable \
        "${common[@]}" \
        --job-name=dependency-compare \
        --output='compare-%j.out' \
        --error='compare-%j.err' \
        --wrap="'$python_bin' compare_dependency_original.py"
)

# --parsable can return jobid;cluster.
compare_job="${compare_job%%;*}"

plot_job=$(
    sbatch --parsable \
        "${common[@]}" \
        --job-name=dependency-plot \
        --dependency="afterok:${compare_job}" \
        --output='plot-%j.out' \
        --error='plot-%j.err' \
        --wrap="'$python_bin' plot_dependency_original.py"
)

plot_job="${plot_job%%;*}"

echo "Comparison job: $compare_job"
echo "Plot job:       $plot_job"