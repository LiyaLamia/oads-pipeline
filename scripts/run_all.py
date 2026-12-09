"""
Run analyses 01-08 and 11 in order (and 10 when alive/dead results exist).

    python run_all.py

09_alive_dead_check.py is not run here: it needs internet access and many hours.
Run it separately (on Wahab), then rerun this script or 10_alive_dead_analysis.py.
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = ["01_url_distribution.py", "02_discipline.py", "03_paper_prevalence.py",
           "04_dataset_vs_software.py", "05_paper_distribution.py", "06_sharing_vs_reuse.py",
           "07_location.py", "08_hosting_service.py", "11_domain_ranking.py"]
if os.path.exists(os.path.join("analysis_out", "09_alive_dead", "check_results.csv")):
    SCRIPTS.append("10_alive_dead_analysis.py")

for s in SCRIPTS:
    print(f"\n========== {s}", flush=True)
    t = time.time()
    r = subprocess.run([sys.executable, os.path.join(HERE, s)])
    if r.returncode:
        sys.exit(f"{s} failed (exit {r.returncode})")
    print(f"---------- {s} done in {time.time() - t:.0f}s", flush=True)
print("\nAll done. Results in analysis_out/")
