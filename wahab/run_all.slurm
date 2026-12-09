#!/bin/bash
# Full run: pipeline, arXiv metadata, analysis, slides and the Escamilla et al. comparison.
#     sbatch wahab/run_all.slurm              (from the oads_pipeline folder)
# The run is resumable by step: if it stops, the log names the step; resubmit with that step, e.g.
#     sbatch --export=ALL,FROM=analysis wahab/run_all.slurm
#SBATCH --job-name=oads-all
#SBATCH --output=logs/oads-all-%j.log
#SBATCH --time=24:00:00
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
# #SBATCH --partition=main
module load container_env python3
cd "$SLURM_SUBMIT_DIR"
if [ -n "$FROM" ]; then
  crun -p ~/envs/oads python run_oads.py --from "$FROM"
else
  crun -p ~/envs/oads python run_oads.py
fi
