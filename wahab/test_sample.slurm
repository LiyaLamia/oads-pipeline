#!/bin/bash
# Quick test on the first 40,000 rows of each prediction file (about 20 minutes). Run this first.
#     sbatch wahab/test_sample.slurm          (from the oads_pipeline folder)
#SBATCH --job-name=oads-sample
#SBATCH --output=logs/oads-sample-%j.log
#SBATCH --time=02:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=16G
# #SBATCH --partition=main                  <- uncomment and set if your account needs a partition
module load container_env python3
cd "$SLURM_SUBMIT_DIR"
crun -p ~/envs/oads python run_oads.py --sample 40000
