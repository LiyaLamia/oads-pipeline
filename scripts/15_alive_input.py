"""
15 - Input lists for the alive/dead check, after removing boilerplate (run with OADS_CLEAN=1).

    OADS_CLEAN=1 python 15_alive_input.py

Outputs (alive_input/):
  oads_urls_clean.csv   every unique OADS-URL left after boilerplate removal, with its class(es),
                        first year, field and hosting service type (truncated URLs are kept; the
                        checker marks the ones it cannot request as 'not_checked')
  pilot_2000.csv        stratified pilot: about 2,000 URLs spread over period x class x service type,
                        so a first estimate covers old and new links, every class and every host kind
  wahab_alive_check.slurm   SLURM job for Wahab (edit the account/partition lines first)
Copy the folder, 09_alive_dead_check.py, common.py and the *.csv maps to Wahab, run the job,
then copy analysis_out_clean/09_alive_dead/ back and run OADS_CLEAN=1 python 10_alive_dead_analysis.py.
"""
import os

import pandas as pd

import common as C

if not C.CLEAN:
    raise SystemExit("Run with OADS_CLEAN=1 so boilerplate URLs are left out.")
out = "alive_input"
os.makedirs(out, exist_ok=True)
data = C.load_data()
o = data[data["cls"].isin(C.OADS_CLASSES)]
u = o.groupby("url").agg(classes=("cls", lambda x: "; ".join(sorted(set(map(str, x))))),
                         main_class=("cls", lambda x: x.astype(str).mode().iat[0]),
                         first_year=("year", "min"), papers=("paper_id", "nunique"),
                         field=(C.DEFAULT_LEVEL, lambda x: x.astype(str).mode().iat[0]))
svc = C.classify_urls(pd.Series(u.index, index=u.index))
u = u.join(svc[["service", "service_type"]]).reset_index()
u["period"] = pd.cut(u["first_year"], [1990, 2005, 2010, 2015, 2020, 2030],
                     labels=["1992-2005", "2006-2010", "2011-2015", "2016-2020", "2021-2024"])
u.to_csv(os.path.join(out, "oads_urls_clean.csv"), index=False)

# stratified pilot: equal share per period x class, inside each cell proportional to service type
cells = u.groupby(["period", "main_class"], observed=True)
per_cell = max(1, round(2000 / cells.ngroups))
parts = []
for _, g in cells:
    n = min(per_cell, len(g))
    parts.append(g.groupby("service_type", group_keys=False)
                 .apply(lambda x: x.sample(max(1, round(n * len(x) / len(g))), random_state=42)
                        if len(x) else x).head(n))
pilot = pd.concat(parts)
pilot.to_csv(os.path.join(out, "pilot_2000.csv"), index=False)

slurm = """#!/bin/bash
#SBATCH --job-name=oads-alive
#SBATCH --output=oads-alive-%j.log
#SBATCH --time=24:00:00
#SBATCH --cpus-per-task=4
#SBATCH --mem=8G
# #SBATCH --partition=main         <- set your partition / account if Wahab needs them
# #SBATCH --account=your_account

module load python3 2>/dev/null || true
cd "$SLURM_SUBMIT_DIR"
export OADS_CLEAN=1
# 1) pilot (about 1-2 hours); 2) full run: comment the pilot line and uncomment the full line.
# The run is resumable: if the job hits the time limit, submit it again and it continues.
python3 09_alive_dead_check.py --input alive_input/pilot_2000.csv
# python3 09_alive_dead_check.py --input alive_input/oads_urls_clean.csv
# python3 09_alive_dead_check.py --wayback        # afterwards: Internet Archive pass for dead/uncertain URLs
"""
with open(os.path.join(out, "wahab_alive_check.slurm"), "w") as f:
    f.write(slurm)
print(f"{len(u):,} unique OADS-URLs after boilerplate removal; pilot {len(pilot):,}")
print(pilot.groupby(["period", "main_class"], observed=True).size().unstack().to_string())
