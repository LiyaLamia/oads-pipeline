"""End-to-end test on a tiny hand-made corpus with known answers.
Run: python -m pytest tests -q   (needs the scripts folder; set OADS_SCRIPTS if it is not ../scripts)"""
import os
import sys

import pandas as pd
import pytest
import yaml

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from pipeline import util as U, s1_ingest, s2_normalize, s3_merge, s4_resolve, check_regression, report  # noqa: E402

SCRIPTS = os.environ.get("OADS_SCRIPTS", os.path.join(os.path.dirname(HERE), "scripts"))
COLS = ["paper_id", "publication_year", "url", "location", "target_sentence", "pred_label_name"]

XML = [
    # A: same URL twice in one paper; MD writes it with a trailing dot and https
    ("2001.00001", 2020, "http://github.com/a/tool", "main_text", "", "author-provided-software"),
    ("2001.00001", 2020, "http://github.com/a/tool", "references", "", "third-party-software"),
    # B: class tie inside the paper -> body wins
    ("2001.00002", 2020, "https://zenodo.org/record/1", "references", "", "third-party-dataset"),
    ("2001.00002", 2020, "https://zenodo.org/record/1", "main_text", "", "author-provided-dataset"),
    # C: XML has the full URL, MD a truncated copy
    ("2001.00003", 2020, "https://example.edu/lab/data/set1.zip", "footnote", "", "author-provided-dataset"),
    # D: the paper's own arXiv page (watermark)
    ("2001.00004", 2020, "http://arxiv.org/abs/2001.00004v2", "main_text", "", "general-url"),
    # E: URL in 6 papers, 5 say software, 1 says dataset
    *[(f"2001.0010{i}", 2020, "https://www.scipy.org/", "references", "", "third-party-software") for i in range(5)],
    ("2001.00105", 2020, "http://scipy.org", "references", "", "third-party-dataset"),
    # bad rows
    ("2001.00006", 2020, "http://x.org", "abstract", "", "general-url"),
    ("2001.00007", 2020, "http://x.org", "main_text", "", "nonsense"),
    # G: email and a local file: kept in the tables with a removal reason, never dropped
    ("2001.00009", 2020, "mailto:a@b.org", "main_text", "", "general-url"),
    ("2001.00009", 2020, "file:///C:/Users/x/d.csv", "main_text", "", "author-provided-dataset"),
    # H: two different URLs joined into one string in XML; MD has the first with a cut-off path
    ("2001.00010", 2020, "https://zenodo.org/record/77.https://github.com/h/tool", "references", "", "third-party-software"),
    # I: XML has junk stuck to the URL, MD has it clean -> the merged key is the clean one
    ("2001.00011", 2020, "https://data.org/sets/abc(2017)", "references", "", "third-party-dataset"),
    # F: only in XML, URL with a space inside (suspect) -> dropped by union_valid
    ("2001.00008", 2020, "http://www.bad.org/my file", "main_text", "", "third-party-dataset"),
]
MD = [
    ("2001.00001", 2020, "https://github.com/a/tool.", "main_text", "", "author-provided-software"),
    ("2001.00002", 2020, "https://zenodo.org/record/1", "main_text", "", "author-provided-dataset"),
    ("2001.00003", 2020, "https://example.edu/lab/data/se", "footnote", "", "author-provided-dataset"),
    ("2001.00008", 2020, "http://unrelated.org/", "main_text", "", "general-url"),
    ("2001.00011", 2020, "https://data.org/sets/abc", "references", "", "third-party-dataset"),
]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    if not os.path.exists(os.path.join(SCRIPTS, "common.py")):
        pytest.skip(f"common.py not found in {SCRIPTS}")
    d = tmp_path_factory.mktemp("corpus")
    for name, rows in (("xml-classification", XML), ("md-classification", MD)):
        os.makedirs(d / name)
        pd.DataFrame(rows, columns=COLS).to_csv(d / name / "2020_predictions.csv", index=False)
    cfg = {"scripts_dir": SCRIPTS, "out_dir": str(d / "out"),
           "corpora": {"arxiv": {"formats": {"xml": str(d / "xml-classification"), "md": str(d / "md-classification")},
                                 "file_pattern": "*_predictions.csv"}},
           "keep_columns": ["publication_year", "target_sentence"], "merge_rule": "union_valid",
           "format_priority": ["xml", "md"], "suspect_flags": ["space_inside", "split_concat"],
           "truncated_prefix_merge": True,
           "type_vote": {"accuracy": 0.9, "alpha": 0.01, "author_provided_many": 5, "tie_min_papers": 3,
                         "oads_thresholds": [0, 10]},
           "regression": {"corpus": "arxiv", "format": "xml",
                          "expected": {"papers": 14, "urls": 17, "oads_urls": 15}},
           "sample_rows": 0}
    with open(d / "config.yaml", "w") as f:
        yaml.safe_dump(cfg, f)
    cfg = U.load_config(str(d / "config.yaml"))
    q1 = s1_ingest.run(cfg)
    s2_normalize.run(cfg, workers=1)
    q3 = s3_merge.run(cfg)
    s4_resolve.run(cfg)
    urls = s4_resolve.load(cfg, "merged")
    reg = check_regression.run(cfg)
    report.run(cfg)
    pairs = s3_merge.load(cfg).set_index(["doc_id", "url_key"])
    cfg["_xml_pairs"] = s3_merge.load(cfg, scope="xml")
    return cfg, q1, q3, pairs, urls.set_index("url_key"), reg


def test_bad_rows_dropped(run):
    q1 = run[1].set_index("format")
    assert q1.loc["xml", "bad_location"] == 1 and q1.loc["xml", "bad_label"] == 1


def test_mention_count_is_max_not_sum(run):
    p = run[3].loc[("2001.00001", "com,github)/a/tool")]
    assert p["n_mentions"] == 2 and p["found_in"] == "xml;md"
    assert p["locations"] == "main_text;references"


def test_tie_goes_to_body(run):
    assert run[3].loc[("2001.00002", "org,zenodo)/record/1"), "label_xml"] == "author-provided-dataset"


def test_truncated_prefix_merged(run):
    p = run[3].loc[("2001.00003", "edu,example)/lab/data/set1.zip")]
    assert p["found_in"] == "xml;md"
    assert ("2001.00003", "edu,example)/lab/data/se") not in run[3].index


def test_self_link(run):
    p = run[3].loc[("2001.00004", "org,arxiv)/abs/2001.00004v2")]
    assert p["self_link"] and p["removed_reason"] == "boilerplate: own arXiv page" and not p["kept"]


def test_removed_kept_in_table(run):
    p = run[3].loc["2001.00009"]
    assert p.loc["mailto:a@b.org", "removed_reason"] == "boilerplate: email address"
    assert p.loc["local_file:file:///C:/Users/x/d.csv", "removed_reason"] == "unreachable: local file"
    assert "mailto:a@b.org" not in run[4].index          # removed URLs are not voted on


def test_union_valid_drops_suspect_single_format(run):
    keys = run[3].loc["2001.00008"].index
    assert not any(k.startswith("org,bad)") for k in keys) and "org,unrelated)" in keys
    q = run[2].iloc[0]
    assert q["pairs_union"] == q["pairs_union_valid"] + 1


def test_type_vote(run):
    u = run[4].loc["org,scipy)"]
    assert u["n_papers"] == 6 and u["majority_type_B"] == "software" and u["k_B"] == 5 and u["n_oads"] == 6
    assert u["majority_type_A"] == "software" and not u["flag"]   # 5 of 6 is within classifier error at a = 0.9


def test_rule_b_keeps_oads_against_general(run):
    u = run[4].loc["org,arxiv)/abs/2001.00004v2"] if "org,arxiv)/abs/2001.00004v2" in run[4].index else None
    assert u is None                          # own arXiv page is removed, so not voted on
    z = run[4].loc["org,zenodo)/record/1"]
    assert z["majority_type_B"] == "dataset" and z["oads_B_0"] and z["oads_B_10"]


def test_scopes_kept_apart(run):
    cfg = run[0]
    for sc in ("merged", "xml", "md"):
        assert os.path.isdir(os.path.join(cfg["out_dir"], "s4_urls", sc, "urls"))
    assert len(cfg["_xml_pairs"]) > 0


def test_regression(run):
    reg = run[5].set_index("measure")
    assert (reg.loc[["papers", "urls", "oads_urls"], "match"] == "yes").all()


def test_report_written(run):
    with open(os.path.join(run[0]["out_dir"], "REPORT.md")) as f:
        txt = f.read()
    assert "Totals per scope" in txt and "S4 class resolution" in txt


def test_chunks_give_same_pairs(run):
    """Splitting a year into chunks of papers must not change any pair."""
    cfg = dict(run[0])
    one = s3_merge.load(cfg).sort_values(["doc_id", "url_key"]).reset_index(drop=True)
    old = s3_merge.MAX_ROWS_PER_CHUNK
    try:
        s3_merge.MAX_ROWS_PER_CHUNK = 5
        s3_merge.run(cfg, force=True)
        many = s3_merge.load(cfg).sort_values(["doc_id", "url_key"]).reset_index(drop=True)
    finally:
        s3_merge.MAX_ROWS_PER_CHUNK = old
        s3_merge.run(cfg, force=True)
    cols = ["doc_id", "url_key", "label", "n_mentions", "locations", "found_in", "removed_reason"]
    pd.testing.assert_frame_equal(one[cols], many[cols])


def test_joined_string_gives_two_urls(run):
    p = run[3].loc["2001.00010"]
    assert set(p.index) == {"org,zenodo)/record/77", "com,github)/h/tool"}
    assert p["from_joined"].all() and (p["label"] == "third-party-software").all()


def test_prefix_merge_keeps_clean_form(run):
    p = run[3].loc["2001.00011"]
    assert list(p.index) == ["org,data)/sets/abc"] and p["found_in"].iloc[0] == "xml;md"


def test_by_format_saved_before_merge(run):
    x = run[0]["_xml_pairs"]
    assert "com,github)/h/tool" in set(x["url_key"])


def test_decide_forms():
    d = s3_merge._decide
    assert d("org,doi)/10.1016/0021-9797(83", "org,doi)/10.1016/0021-9797(83)90436-8", 12, 1)[0] == "long"
    assert d("org,arxiv)/abs/1311.3599", "org,arxiv)/abs/1311.3599.2", 5, 1)[0] == "short"
    assert d("com,github)/Jl-", "com,github)/Jl-wei/APIA2022", 1, 1)[0] == "long"
    assert d("com,x)/pii/S0019103507003132", "com,x)/pii/S0019103507003132doi:10.1016/j.icarus.2007", 2, 1)[0] == "short"
    assert d("org,x)/slides/a", "org,x)/slides/a.pdf", 1, 1)[0] == "long"


def test_final_class_and_needs_check():
    tv = {"alpha": 0.01, "author_provided_many": 5, "oads_check_pct": 10}
    u = pd.DataFrame({
        # keras-like: General majority, 17% OADS -> General URL, needs check
        "n_dataset": [24, 0, 1], "n_software": [403, 5, 0], "n_project": [3, 0, 0], "n_general": [2104, 1, 1],
        "n_dataset_author": [4, 0, 1], "n_dataset_third_party": [20, 0, 0],
        "n_software_author": [100, 1, 0], "n_software_third_party": [303, 4, 0],
        "n_author": [104, 1, 1], "n_papers": [2534, 6, 2], "n_oads": [430, 5, 1],
        "pct_papers_oads": [17.0, 83.3, 50.0], "q_A": [1.0, 1.0, 1.0],
        "majority_type_A": ["general", "software", "dataset"]})
    s4_resolve._final_class(u, tv)
    assert list(u["final_class"]) == ["General URL", "Third-party software", "Author-provided dataset"]
    assert list(u["needs_check"]) == [True, False, True]
    assert "General by majority" in u["check_reason"][0] and "author-provided in many" in u["check_reason"][0]
    assert u["check_reason"][2] == "tie between types"


def test_final_class_in_output(run):
    u = run[4].loc["org,scipy)"]
    assert u["final_class"] == "Third-party software" and not u["needs_check"]
