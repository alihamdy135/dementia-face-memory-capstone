# Evaluation Figures

All figures in `figures_color/` are Python-generated outputs or copies of the project's existing Python-generated report assets. Their existing color palettes are preserved. The report PDF uses monochrome typography and tables while keeping these original-color figures.

| File | Figure | X axis | Y axis |
|---|---|---|---|
| `01_test_metrics.svg` | Face identification on FEI | Metric cards | Result value |
| `02_dataset_split.svg` | FEI split counts | Image count | Split |
| `03_test_outcomes.svg` | Test decisions | Decision category | Count |
| `04_similarity_distribution.svg` | Similarity scores | Best cosine similarity | Share of queries per bin |
| `05_margin_distribution.svg` | Top-two score margin | Best score minus second-best score | Share of queries per bin |
| `06_detection_encoding_failures.svg` | Detection/encoding failures | Failure rate | Image group |
| `07_identity_recall.svg` | Correct test queries per identity | Correct queries per identity | Number of people |
| `08_validation_operating_curve.svg` | Validation operating curve | Unknown FPIR | Known Top-1 accuracy |
| `09_cpu_latency.svg` | Local CPU processing latency | Statistic (mean, median, p95, maximum) | Milliseconds per query |
| `10_decision_flow.svg` | Recognition decision flow | Stages | No numeric axis |
| `confusion_matrix.svg` | Anonymized test confusion matrix | Predicted identity class | True identity class |
| `accuracy_fpir_threshold.svg` | Accuracy and FPIR by threshold | Similarity threshold | Accuracy / FPIR |

Test values are aggregated; figure identity labels are anonymous. The CPU latency figure measures the local x86-64 computer's image processing path, not camera-to-audio response on Pi 3.
