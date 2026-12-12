"""Fast regression checks; no model fitting or source data needed."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import pandas as pd
from statsmodels.stats.multitest import multipletests

from crc_palette import cluster_colors, PAIRED, TUMOR_COLOR
from t07_lib import bh_line, current_variant
from t02_pair import GROUP1, GROUP2, RES


class CRCRevisions(unittest.TestCase):
    def test_notebook_runner_calls_repeated_draw_public_api(self):
        import t02_clusterde as workflow
        adata, expected = object(), object()
        with patch.object(workflow, "find_markers", return_value=expected, create=True) as public:
            with patch.object(workflow, "new_sim", return_value="simulator"):
                result = workflow.run_notebook_analysis(adata)
        self.assertIs(result, expected)
        public.assert_called_once_with(
            adata, "cluster", GROUP1, GROUP2, fdr=workflow.FDR,
            null_kwargs={"simulator": "simulator", "seed": workflow.SEED},
            cluster_fn=workflow.spatial_leiden_two_clusters,
            cluster_kwargs=workflow.CLUSTER_KWARGS, correct=True,
        )

    def test_null_model_matches_notebook_default_covariance(self):
        import t02_clusterde as workflow
        with patch.object(workflow, "SpatialNegBinCopula") as simulator:
            workflow.new_sim()
        simulator.assert_called_once_with(mean_df=30, spatial_cols=("x_um", "y_um"))

    def test_notebook_public_api_defaults_are_explicitly_verified(self):
        import inspect
        from clusterde_py import find_markers
        signature = inspect.signature(find_markers)
        self.assertEqual(signature.parameters["n_rep"].default, 20)
        self.assertEqual(signature.parameters["contrast_method"].default, "diff")
        self.assertEqual(signature.parameters["threshold"].default, "DS")

    def test_ensemble_selection_is_not_a_mean_contrast_cutoff(self):
        from t02_notebook_clusterde import result_table
        from t07_lib import summarize
        genes = pd.DataFrame(dict(naive_pval=[0.01, 0.8], naive_padj=[0.02, 0.8],
                                  naive_logfc=[1.0, 1.0]), index=["a", "b"])
        public = pd.DataFrame(dict(target_pval=[0.2, 0.3], contrast_score=[0.1, 2.0],
                                   record=[0.5, 0.45], is_DE=[True, False]), index=genes.index)
        table = result_table(genes, public).set_index("gene")
        np.testing.assert_array_equal(table.is_DE, public.is_DE)
        np.testing.assert_allclose(table.record, public.record)
        np.testing.assert_allclose(table.contrast, public.contrast_score)
        self.assertNotIn("null_pval", table)
        self.assertNotIn("q", table)
        self.assertEqual(summarize(table)["n_cde"], 1)
        self.assertTrue(np.isnan(summarize(table)["threshold"]))

    def test_failed_notebook_cell_is_not_successful_evidence(self):
        import json
        import tempfile
        from t02_notebook_audit import audit_notebook
        notebook = {"cells": [
            {"cell_type": "code", "source": ["rank_genes_groups(); naive_df"],
             "outputs": [{"data": {"text/plain": ["0 ENSG000001 2.0 1.0 0.01 0.02"]}}]},
            {"cell_type": "code", "source": ["result = find_markers(adata, correct=True)"],
             "execution_count": None, "outputs": [{"output_type": "error", "ename": "TypeError",
                 "evalue": "unexpected keyword argument center"}]},
        ]}
        genes = pd.DataFrame({"naive_pval": [0.01], "naive_padj": [0.02]}, index=["ENSG000001"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.ipynb"
            path.write_text(json.dumps(notebook))
            audit = audit_notebook(path, genes)
        self.assertTrue(audit["naive_matches_saved_output"])
        self.assertEqual(audit["naive_marker_count"], 1)
        self.assertFalse(audit["clusterde_calls"][0]["has_successful_saved_result"])
        self.assertEqual(audit["clusterde_calls"][0]["errors"][0]["type"], "TypeError")

    def test_truncated_notebook_table_checks_count_and_displayed_rows(self):
        import json
        import tempfile
        from t02_notebook_audit import audit_notebook
        notebook = {"cells": [{"cell_type": "code", "source": ["rank_genes_groups(); naive_df"],
            "outputs": [{"data": {"text/plain": [
                "0 ENSG000001 2.0 1.0 0.01 0.02\n...\n[2 rows x 5 columns]"
            ]}}]}]}
        genes = pd.DataFrame({"naive_pval": [0.01, 0.02], "naive_padj": [0.02, 0.03]},
                             index=["ENSG000001", "ENSG000002"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.ipynb"
            path.write_text(json.dumps(notebook))
            audit = audit_notebook(path, genes)
            self.assertEqual(audit["naive_marker_count"], 2)
            self.assertEqual(audit["naive_displayed_rows"], 1)
            self.assertFalse(audit["all_naive_identities_verified"])
            with self.assertRaisesRegex(AssertionError, "count"):
                audit_notebook(path, genes.iloc[:1])
            wrong = genes.copy()
            wrong.iloc[0, 0] = 0.009
            with self.assertRaises(AssertionError):
                audit_notebook(path, wrong)

    def test_saved_selected_gene_and_infinite_score_are_verified(self):
        import json
        import tempfile
        from t02_notebook_audit import audit_selected_result
        notebook = {"cells": [{"source": ['result = find_markers(adata)\nresult[result["is_DE"]]'],
            "outputs": [{"data": {"text/plain": ["ENSG000001 0.0 inf 1.0 True"]}}]}]}
        result = pd.DataFrame({"target_pval": [0.], "contrast_score": [np.inf],
                               "record": [1.], "is_DE": [True]}, index=["ENSG000001"])
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "reference.ipynb"
            path.write_text(json.dumps(notebook))
            self.assertTrue(audit_selected_result(path, result)["saved_selected_values_match"])
            with self.assertRaisesRegex(AssertionError, "selected genes differ"):
                audit_selected_result(path, result.assign(is_DE=False))

    def test_histogram_accounts_for_infinite_selected_scores(self):
        from export_ggplot_data import contrast_histogram
        genes = pd.DataFrame({"contrast": [-3., 0., 20., np.inf, -np.inf, np.nan],
                              "is_DE": [False, False, False, True, False, False]})
        hist, summary = contrast_histogram(genes)
        self.assertEqual((hist.not_called + hist.called).sum(), 3)
        self.assertEqual(hist.called.sum(), 0)
        self.assertEqual(summary["n_posinf"], 1)
        self.assertEqual(summary["n_neginf"], 1)
        self.assertEqual(summary["n_nan"], 1)
        self.assertEqual(summary["n_selected_nonfinite"], 1)
        self.assertEqual(summary["n_clipped_above"], 1)

    def test_pair_is_3_vs_7(self):
        self.assertEqual((GROUP1, GROUP2, RES), ("3", "7", 1.2))

    def test_colors_follow_overlap_not_label_number(self):
        obs = pd.DataFrame({
            "spatialleiden_res=0.3": [0] * 8 + [1] * 4,
            "spatialleiden_res=0.5": [0] * 5 + [1] * 3 + [2] * 4,
            "Periphery": ["Tissue"] * 8 + ["Tumor"] * 4,
        })
        colors = cluster_colors(obs, ("0.3", "0.5"))
        self.assertEqual(colors["0.3"]["1"], TUMOR_COLOR)
        self.assertEqual(colors["0.5"]["2"], TUMOR_COLOR)
        self.assertEqual(colors["0.3"]["0"], colors["0.5"]["0"])
        self.assertNotEqual(colors["0.5"]["0"], colors["0.5"]["1"])
        self.assertEqual(colors, cluster_colors(obs, ("0.3", "0.5")))
        for palette in colors.values():
            self.assertEqual(len(palette), len(set(palette.values())))
            self.assertTrue(set(palette.values()) <= set(PAIRED))

    def test_color_assignment_maximizes_total_overlap(self):
        # A greedy per-cluster assignment would give both new labels one color.
        obs = pd.DataFrame({
            "spatialleiden_res=0.3": [0] * 9 + [1] * 4,
            "spatialleiden_res=0.5": [0] * 5 + [1] * 4 + [0] * 4,
        })
        colors = cluster_colors(obs, ("0.3", "0.5"))
        self.assertEqual(colors["0.5"]["0"], colors["0.3"]["1"])
        self.assertEqual(colors["0.5"]["1"], colors["0.3"]["0"])

    def test_bh_line_is_rank_scaled_in_pvalue_units(self):
        ranks, line = bh_line(100, alpha=0.05)
        np.testing.assert_array_equal(ranks, np.arange(1, 101))
        np.testing.assert_allclose(line, ranks * 0.05 / 100)
        self.assertAlmostEqual(line[-1], 0.05)

    def test_bh_is_step_up_not_independent_pointwise_rejection(self):
        p = np.array([0.01, 0.026, 0.027, 0.9])
        rejected, _, _, _ = multipletests(p, alpha=0.05, method="fdr_bh")
        _, line = bh_line(len(p))
        np.testing.assert_array_equal(rejected, [True, True, True, False])
        self.assertFalse(p[1] <= line[1])

    def test_marker_plot_uses_raw_pvalues_solid_black_bh_and_stepup_calls(self):
        from contextlib import ExitStack
        import matplotlib.pyplot as plt
        import t07_s20 as plot
        obs = pd.DataFrame(dict(array_row=[0, 0, 1, 1], array_col=[0, 1, 0, 1],
                                x_um=[0, 8, 0, 8], y_um=[8, 8, 0, 0]))
        p = np.array([0.01, 0.026, 0.027, 0.9])
        _, padj, _, _ = multipletests(p, method="fdr_bh")
        genes = pd.DataFrame(dict(naive_pval=p, naive_padj=padj))
        first = np.array([True, True, False, False])
        with ExitStack() as stack:
            for name, value in {
                "crop_obs": obs, "pair_masks": (np.ones(4, bool), first, ~first),
                "pair_colors": (PAIRED[0], PAIRED[2]),
                "pair_info": dict(group1="3", group2="7"),
                "current_variant": "base_c1", "load_genes": genes,
            }.items():
                stack.enter_context(patch.object(plot.L, name, return_value=value))
            saved = stack.enter_context(patch.object(plot, "save"))
            plot.main()
            fig = saved.call_args.args[0]
            try:
                axis = fig.axes[1]
                self.assertEqual((axis.get_xscale(), axis.get_yscale()), ("linear", "linear"))
                self.assertEqual(axis.get_ylabel(), "p-value")
                line = axis.lines[0]
                self.assertEqual((line.get_color(), line.get_linestyle()), ("black", "-"))
                np.testing.assert_allclose(line.get_ydata(), np.arange(1, 5) * 0.05 / 4)
                called = axis.collections[1].get_offsets()
                np.testing.assert_allclose(called[:, 1], p[:3])
                self.assertFalse(any("BH cutoff" in text.get_text() for text in axis.texts))
            finally:
                plt.close(fig)

    def test_stale_pair_cache_is_rejected(self):
        with patch("t07_lib.Path.read_text", return_value='{"variant":"base_c1","group1":"1","group2":"3","resolution":1.2}'):
            with self.assertRaisesRegex(ValueError, "Stale pair cache"):
                current_variant()

    def test_current_pair_cache_is_accepted(self):
        metadata = dict(variant="base_c1", group1=GROUP1, group2=GROUP2, resolution=RES,
                        subset_sha256="current-input")
        import json
        with patch("t07_lib.Path.read_text", return_value=json.dumps(metadata)):
            with patch("t07_lib.subset_fingerprint", return_value="current-input"):
                self.assertEqual(current_variant(), "base_c1")
            with patch("t07_lib.subset_fingerprint", return_value="revised-input"):
                with self.assertRaisesRegex(ValueError, "Stale input"):
                    current_variant()


if __name__ == "__main__":
    unittest.main()
