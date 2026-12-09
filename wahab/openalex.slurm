#!/bin/bash
# OpenAlex topics for every paper. Needs internet from the compute node and your API key.
# Set the key in the terminal first (never write it in this file), then submit; --export passes it to the job:
#     export OPENALEX_API_KEY=your_key
#     sbatch --export=ALL wahab/openalex.slurm
# Progress is saved: if the daily budget runs out or the job hits its time limit, submit it again the next day.
#SBATCH --job-name=oads-openalex
#SBATCH --output=logs/oads-openalex-%j.log
#SBATCH --time=24:00:00
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
# #SBATCH --partition=main
module load container_env python3
cd "$SLURM_SUBMIT_DIR"
if [ -z "$OPENALEX_API_KEY" ]; then echo "OPENALEX_API_KEY is not set: see the top of this file."; exit 1; fi
crun -p ~/envs/oads python run_oads.py --only openalex
