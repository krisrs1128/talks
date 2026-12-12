"""Compare saved notebook evidence with the talk's naive results, without executing it.

The original notebook is read-only. Stale conclusions/outputs are not treated as
successful computations. Set CRC_NOTEBOOK to audit another copy.
"""
import ast
import hashlib
import json
import os
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
from crc_common import ANALYSIS, CRC_DIR

REFERENCE = Path(os.environ.get("CRC_NOTEBOOK", str(CRC_DIR / "15-visium-clusterDE-analysis (1).ipynb")))


def audit_notebook(path, genes):
    raw = Path(path).read_bytes()
    notebook = json.loads(raw)
    naive_rows, calls = [], []
    saved_count = None
    truncated = False
    for index, cell in enumerate(notebook["cells"]):
        if cell["cell_type"] != "code":
            continue
        source = "".join(cell["source"])
        if "rank_genes_groups" in source and "naive_df" in source:
            for output in cell.get("outputs", []):
                text = "".join(output.get("data", {}).get("text/plain", []))
                count_match = re.search(r"\[(\d+) rows x \d+ columns\]", text)
                if count_match:
                    saved_count = int(count_match.group(1))
                truncated = truncated or "..." in text
                for line in text.splitlines():
                    fields = line.split()
                    if len(fields) == 6 and fields[1].startswith("ENSG"):
                        naive_rows.append((fields[1], float(fields[4]), float(fields[5])))
        try:
            tree = ast.parse(source)
        except SyntaxError:
            continue
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id in ("find_markers", "find_markers_single"):
                errors = [{"type": o["ename"], "message": o["evalue"],
                           "traceback": o.get("traceback", [])}
                          for o in cell.get("outputs", []) if o.get("output_type") == "error"]
                calls.append(dict(cell=index, function=call.func.id,
                                  arguments=[ast.unparse(a) for a in call.args],
                                  keywords={k.arg: ast.unparse(k.value) for k in call.keywords},
                                  execution_count=cell.get("execution_count"), errors=errors,
                                  has_successful_saved_result=any(
                                      o.get("output_type") == "execute_result" for o in cell.get("outputs", [])) and not errors))
    if not naive_rows:
        raise ValueError("No saved naive marker table found; cannot verify notebook agreement")
    reference = pd.DataFrame(naive_rows, columns=["gene", "pval", "padj"]).set_index("gene")
    called = genes[genes.naive_padj <= 0.05]
    if saved_count is None:
        if truncated:
            raise ValueError("Truncated naive table has no saved total count")
        saved_count = len(reference)
    if saved_count != len(called):
        raise AssertionError(f"Naive marker count differs: notebook={saved_count}, rerun={len(called)}")
    if not set(reference.index) <= set(called.index):
        raise AssertionError("Displayed naive marker identities differ from the saved notebook output")
    if not truncated and set(reference.index) != set(called.index):
        raise AssertionError("Naive marker identities differ from the saved notebook output")
    np.testing.assert_allclose(genes.loc[reference.index, "naive_pval"], reference.pval, rtol=1e-5, atol=0)
    np.testing.assert_allclose(genes.loc[reference.index, "naive_padj"], reference.padj, rtol=1e-5, atol=0)
    return dict(source=str(Path(path).resolve()), sha256=hashlib.sha256(raw).hexdigest(),
                naive_marker_count=saved_count, naive_marker_genes=reference.index.tolist(),
                naive_displayed_rows=len(reference), all_naive_identities_verified=len(reference) == saved_count,
                naive_matches_saved_output=True, displayed_pvalue_rtol=1e-5,
                clusterde_calls=calls)


def audit_selected_result(path, result):
    """Compare saved selected rows, without claiming unsaved contrasts match."""
    notebook = json.loads(Path(path).read_bytes())
    rows = []
    truncated = False
    for cell in notebook["cells"]:
        source = "".join(cell.get("source", []))
        if "find_markers(" not in source or 'result[result["is_DE"]]' not in source:
            continue
        for output in cell.get("outputs", []):
            text = "".join(output.get("data", {}).get("text/plain", []))
            truncated = truncated or "..." in text
            for line in text.splitlines():
                fields = line.split()
                if len(fields) == 5 and fields[0].startswith("ENSG"):
                    rows.append((fields[0], float(fields[1]), float(fields[2]),
                                 float(fields[3]), fields[4] == "True"))
    if not rows:
        raise ValueError("No saved selected-gene rows to compare")
    reference = pd.DataFrame(rows, columns=["gene", "target_pval", "contrast_score", "record", "is_DE"]).set_index("gene")
    called = result[result.is_DE]
    if not set(reference.index) <= set(called.index) or (not truncated and set(reference.index) != set(called.index)):
        raise AssertionError("ClusterDE selected genes differ from saved notebook output")
    for column in ["target_pval", "contrast_score", "record"]:
        np.testing.assert_allclose(called.loc[reference.index, column], reference[column], rtol=1e-5, atol=0)
    return dict(selected_genes=called.index.tolist(), displayed_rows_verified=len(reference),
                all_selected_identities_verified=not truncated,
                saved_selected_values_match=True)


if __name__ == "__main__":
    from t07_lib import current_variant, load_genes
    report = audit_notebook(REFERENCE, load_genes(current_variant()))
    report["clusterde_selected_result"] = audit_selected_result(
        REFERENCE, pd.read_parquet(ANALYSIS / "notebook_public.parquet"))
    output = ANALYSIS / "notebook_comparison.json"
    output.write_text(json.dumps(report, indent=2))
    print(f"Naive: {report['naive_marker_count']} calls; {report['naive_displayed_rows']} displayed rows agree")
    for call in report["clusterde_calls"]:
        print(f"Notebook cell {call['cell']}: {call['function']}, successful saved result: {call['has_successful_saved_result']}")
        for error in call["errors"]:
            print(f"  {error['type']}: {error['message']}")
    print("wrote", output)
