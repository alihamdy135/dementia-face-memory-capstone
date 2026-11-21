# Results Folder

- `results.csv`: headline test metrics with split/status and interpretation notes.
- `poster_metrics.csv`: the project's public aggregate metric table.
- `poster_report.json`: aggregate evaluation protocol and metric summary.
- `model_component_summary.csv`: makes explicit which metrics belong to the complete pipeline and which standalone component metrics were not measured.
- `figures_color/`: original-color PNG and SVG plots for the paper/poster, plus the confusion matrix and threshold curve. The public ZIP keeps the SVGs; the local folder has both PNG and SVG exports, and the full PDF embeds all charts in color.
- `plot_fei_poster.py`: original Python/Matplotlib figure generator.
- [`figure_index.md`](figure_index.md): plot titles and axis names.

All reported scores are from the combined YuNet + SFace + cosine-matching system, not from standalone evaluation of the pretrained detector and recognizer.
