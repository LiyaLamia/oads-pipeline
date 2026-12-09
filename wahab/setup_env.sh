#!/bin/bash
# One-time setup on Wahab: run on the LOGIN node (it needs internet), from the oads_pipeline folder:
#     bash wahab/setup_env.sh
# Creates a Python environment in ~/envs/oads with the packages this code needs, plus Node.js for the slides.
# Uses ODU's container Python (module container_env python3 + crun), as described at
# https://wiki.hpc.odu.edu/Software/Conda . If a command fails, check that page for the current module names.
set -e
module load container_env python3
mkdir -p ~/envs
[ -d ~/envs/oads ] || crun -c -s -p ~/envs/oads
crun -p ~/envs/oads pip install -r requirements.txt
crun -p ~/envs/oads conda install -y -c conda-forge nodejs     # only needed for the slides
crun -p ~/envs/oads python -c "import pandas, pyarrow, yaml, matplotlib, scipy; print('Python packages OK')"
crun -p ~/envs/oads node --version && echo "Node.js OK"
