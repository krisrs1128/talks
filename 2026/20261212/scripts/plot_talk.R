#!/usr/bin/env Rscript
# Render talk figures from analysis/plot_data tables prepared by export_ggplot_data.py.
suppressPackageStartupMessages({
  library(ggplot2)
  library(patchwork)
  library(readr)
  library(dplyr)
})

script_arg <- grep("^--file=", commandArgs(trailingOnly = FALSE), value = TRUE)
script_path <- normalizePath(sub("^--file=", "", script_arg), mustWork = TRUE)
root <- dirname(dirname(script_path))
data_dir <- file.path(root, "analysis", "plot_data")
fig_dir <- file.path(root, "figures")

read_plot <- function(name) read_tsv(file.path(data_dir, name), show_col_types = FALSE)
save_plot <- function(plot, name, width, height) {
  ggsave(file.path(fig_dir, name), plot, width = width, height = height,
         units = "in", dpi = 200, bg = "white", limitsize = FALSE)
}

# Quiet, slide-scale type with generous blank space and no decorative grid.
talk_theme <- function(base_size = 14) {
  theme_minimal(base_size = base_size, base_family = "sans") +
    theme(
      text = element_text(colour = "#1F2937"),
      plot.title = element_text(face = "plain", size = rel(1.18), hjust = 0,
                                margin = margin(b = 10)),
      axis.title = element_text(size = rel(.9)),
      axis.text = element_text(colour = "#374151"),
      panel.grid = element_blank(),
      axis.line = element_line(colour = "#374151", linewidth = .35),
      axis.ticks = element_line(colour = "#374151", linewidth = .3),
      strip.background = element_blank(),
      strip.text = element_text(face = "plain", colour = "#1F2937"),
      plot.background = element_rect(fill = "white", colour = NA),
      panel.background = element_rect(fill = "white", colour = NA),
      plot.margin = margin(12, 16, 12, 16)
    )
}

# S05 — a single point cloud and a single gene-expression strip.
if (!("--crc-only" %in% commandArgs(trailingOnly = TRUE))) {
pca <- read_plot("s05_pca.tsv")
cut <- read_plot("s05_cut.tsv")
expr <- read_plot("s05_expression.tsv")
cluster_cols <- c("cluster 1" = "#7d4b7e", "cluster 2" = "#169860")
p_scat <- ggplot(pca, aes(pc1, pc2, colour = cluster)) +
  geom_point(size = .7, alpha = .58) +
  geom_path(data = cut, aes(x, y), inherit.aes = FALSE, colour = "#9d9d9d",
            linewidth = .8) +
  scale_colour_manual(values = cluster_cols, guide = "none") +
  labs(x = "PC1", y = "PC2") +
  talk_theme() + theme(axis.text = element_blank(), axis.ticks = element_blank())
p_expr <- ggplot(expr, aes(expression, y = cluster, colour = cluster)) +
  geom_point(position = position_jitter(height = .13, width = 0), size = .65, alpha = .55) +
  stat_summary(aes(group = cluster), fun = mean, geom = "point", shape = 95,
               size = 8, colour = "#1F2937") +
  scale_colour_manual(values = cluster_cols, guide = "none") +
  scale_y_discrete(labels = c("cluster 1" = "1", "cluster 2" = "2")) +
  labs(x = "simulated expression", y = "cluster") + talk_theme() +
  theme(panel.grid = element_blank())
save_plot(p_scat / p_expr, "s05_selection_bias_scatter.png", 6.5, 6.5)

pvals <- read_plot("s05_pvalues.tsv")
called <- read_plot("s05_counts.tsv")$called[[1]]
p_hist <- ggplot(pvals, aes(p)) +
  geom_histogram(breaks = seq(0, 1, length.out = 41), fill = "#424242",
                 colour = "white", linewidth = .2) +
  annotate("text", x = .98, y = Inf,
           label = paste("Selects", called, "genes"),
           hjust = 1, vjust = 1.25, size = 4.5, colour = "#424242") +
  scale_y_continuous(expand = c(0, 0)) +
  labs(x = "p-value", y = "genes") + talk_theme()
save_plot(p_hist, "s05_pvalue_hist.png", 6.5, 3.5)
}

# S17 — the source coordinate rows are one raster tile per 8µm bin.
s17 <- read_plot("s17_map.tsv")
s17$panel <- factor(s17$panel, levels = c("Tumor and rest", "Cell types"))
s17_labels <- read_plot("s17_labels.tsv")
s17_labels$panel <- factor(s17_labels$panel, levels = c("Tumor and rest", "Cell types"))
s17_labels$label <- dplyr::recode(s17_labels$label, "Smooth Muscle" = "Smooth\nMuscle",
                                  "Intestinal Epithelial" = "Intestinal\nEpithelial")
s17_labels$x <- pmin(pmax(s17_labels$x, min(s17$x) + 120), max(s17$x) - 120)
p_s17 <- ggplot(s17, aes(x, y, fill = fill)) +
  geom_tile(width = 8, height = 8) +
  geom_label(data = s17_labels, aes(x, y, label = label), inherit.aes = FALSE,
             size = 3.2, fontface = "bold", linewidth = 0,
             fill = scales::alpha("white", .72), colour = "#1F2937", label.padding = unit(.1, "lines")) +
  facet_wrap(~panel, nrow = 1) + scale_fill_identity() + scale_y_reverse() +
  coord_fixed(expand = FALSE) + labs(x = NULL, y = NULL) +
  talk_theme(13) + theme_void(base_size = 13) +
  theme(strip.text = element_blank(), plot.margin = margin(0, 0, 0, 0))
save_plot(p_s17, "s17_crc_celltypes.png", 11, 5)

# S19 — facet strip labels carry only the number of domains; no legend or axes.
s19 <- read_plot("s19_maps.tsv")
s19$resolution <- factor(s19$resolution, levels = unique(s19$resolution))
k_by_resolution <- s19 |> distinct(resolution, k)
resolution_labels <- setNames(paste0("k = ", k_by_resolution$k, " · res ", k_by_resolution$resolution),
                              k_by_resolution$resolution)
p_s19 <- ggplot(s19, aes(x, y, fill = fill)) + geom_tile(width = 8, height = 8) +
  facet_wrap(~resolution, nrow = 1, labeller = labeller(resolution = resolution_labels)) + scale_fill_identity() + scale_y_reverse() + coord_fixed(expand = FALSE) +
  labs(x = NULL, y = NULL) + theme_void(base_size = 14) +
  theme(strip.text = element_text(size = 14, hjust = .5, margin = margin(b = 5)),
        plot.margin = margin(5, 5, 5, 5))
save_plot(p_s19, "s19_leiden_resolutions.png", 11, 3.5)

# S20 — spatial pair and ordinary-scale BH ranking.
s20_map <- read_plot("s20_map.tsv")
s20_labels <- read_plot("s20_labels.tsv")
p_map <- ggplot(s20_map, aes(x, y, fill = fill)) + geom_tile(width = 8, height = 8) +
  geom_label(data = s20_labels, aes(x, y, label = label), inherit.aes = FALSE,
             size = 4.1, fontface = "bold", linewidth = 0, fill = scales::alpha("white", .75),
             colour = "#1F2937") +
  scale_fill_identity() + scale_y_reverse() + coord_fixed(expand = FALSE) + labs(x = NULL, y = NULL) +
  theme_void(base_size = 13) + theme(plot.margin = margin(0, 0, 0, 0))
s20 <- read_plot("s20_ranked.tsv")
s20$called <- factor(s20$called, levels = c(FALSE, TRUE))
rank_limit <- min(nrow(s20), max(50, ceiling(1.4 * sum(s20$called == "TRUE"))))
p_rank <- ggplot(filter(s20, rank <= rank_limit), aes(rank, p)) +
  geom_point(aes(colour = called), size = .55, alpha = .75) +
  geom_line(aes(y = bh), colour = "#1F2937", linewidth = .65) +
  annotate("text", x = Inf, y = Inf, label = paste0(sum(s20$called == "TRUE"), " of ", nrow(s20), "\ngenes called"),
           hjust = 1.05, vjust = 1.15, colour = "#C73333", size = 4.2) +
  scale_colour_manual(values = c("FALSE" = "#9CA3AF", "TRUE" = "#C73333"), guide = "none") +
  scale_x_continuous(labels = scales::label_comma()) +
  labs(x = "gene rank", y = "p-value") + talk_theme(13)
save_plot(p_map + p_rank + plot_layout(widths = c(1.15, 1)), "s20_pair_regions.png", 11, 5)

# S22 — notebook's finite-score histogram; nonfinite selected scores are explicit.
# No inferred cutoff is applied to ensemble means.
s22 <- read_plot("s22_hist.tsv")
s22_long <- bind_rows(
  transmute(s22, left, right, count = not_called, status = "Other tested genes"),
  transmute(s22, left, right, count = called, status = "Selected")
)
summary <- read_plot("s22_summary.tsv")
p_s22 <- ggplot(s22_long, aes(xmin = left, xmax = right, ymin = 0, ymax = count, fill = status)) +
  geom_rect(data = filter(s22_long, status == "Other tested genes"), colour = NA) +
  geom_rect(data = transmute(s22, left, right, ymin = not_called, ymax = not_called + called,
                             status = "Selected"), aes(xmin = left, xmax = right, ymin = ymin, ymax = ymax),
            inherit.aes = FALSE, fill = "#C73333") +
  scale_fill_manual(values = c("Other tested genes" = "#9CA3AF", "Selected" = "#C73333"), guide = "none") +
  geom_vline(xintercept = 0, colour = "#C73333", linewidth = .55) +
  scale_x_continuous(expand = expansion(mult = 0)) +
  scale_y_continuous(expand = expansion(mult = c(0, .28))) +
  labs(x = if (isTRUE(summary$has_record[[1]])) "Mean corrected contrast score" else "contrast score",
       y = "genes") + talk_theme(13) +
  theme(plot.caption = element_text(hjust = 0, size = 10))
save_plot(p_s22, "s22_contrast_hist.png", 8, 5)

# S23 — same coordinates and orientation for domains and selected-gene expression.
s23 <- read_plot("s23_expression.tsv")
gene_label <- paste0(unique(s23$symbol), " (", unique(s23$gene), ")")
p_gene <- ggplot(s23, aes(x, y, fill = expression)) +
  geom_tile(width = 8, height = 8) +
  scico::scale_fill_scico(name = "log1p(count)", palette = "glasgow") +
  scale_y_reverse() + coord_fixed(expand = FALSE) +
  labs(title = gene_label, x = NULL, y = NULL) + theme_void(base_size = 12) +
  theme(plot.title = element_text(size = 12, hjust = .5),
        legend.position = "bottom", plot.margin = margin(5, 5, 5, 5))
save_plot((p_map + labs(title = "Tested domains") +
             theme(plot.title = element_text(size = 12, hjust = .5))) + p_gene,
          "s23_selected_gene.png", 11, 5.5)

# S24 — random genes significant under the naive test but not selected by ClusterDE.
s24 <- read_plot("s24_naive_only.tsv")
s24$label <- factor(s24$label, levels = unique(s24$label))
p_s24 <- ggplot(s24, aes(x, y, fill = expression)) +
  geom_tile(width = 8, height = 8) +
  facet_wrap(~label, nrow = 1) +
  scico::scale_fill_scico(name = "log1p(count)", palette = "glasgow") +
  scale_y_reverse() + coord_fixed(expand = FALSE) + labs(x = NULL, y = NULL) +
  theme_void(base_size = 12) +
  theme(strip.text = element_text(size = 11, margin = margin(b = 4)),
        legend.position = "bottom", plot.margin = margin(5, 5, 5, 5))
save_plot(p_s24, "s24_naive_only_genes.png", 14, 4.5)

message("Rendered ggplot2 talk figures into ", fig_dir)
