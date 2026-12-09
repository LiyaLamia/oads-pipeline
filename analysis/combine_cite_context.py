"""Joins the MD and XML outputs of cite_context.py into cite_context_all_years.csv."""
import glob
import pandas as pd
from paths import OUT

d = f"{OUT}/analysis/cite_context"
parts = [pd.read_csv(f) for f in sorted(glob.glob(f"{d}/cite_context_md_*.csv")) + sorted(glob.glob(f"{d}/cite_context_xml_*.csv"))]
pd.concat(parts).to_csv(f"{d}/cite_context_all_years.csv", index=False)
print("cite_context_all_years.csv:", sum(len(p) for p in parts), "rows")
