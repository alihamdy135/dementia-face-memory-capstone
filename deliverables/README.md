# Capstone Delivery Package

This folder is the organized English-language handoff for the Memento / Dementia Face Memory capstone.

`capstone_deliverables_public.zip` is the clean archive for sharing from GitHub. It preserves the folder layout below but excludes the FEI images and ONNX weights. The complete local folder has the 342 MB research dataset available through a local-only symlink and includes the ONNX weight files.

## Contents

1. [`01_results/`](01_results/) - benchmark CSVs, JSON summary, Python figure source, and the original-color generated graphs.
2. [`02_dataset/`](02_dataset/) - dataset provenance, evaluation split description, and a local-only link to the FEI images already present in the project.
3. [`03_pi3_models/`](03_pi3_models/) - the YuNet and SFace ONNX model files, model licenses, checksums, and Raspberry Pi 3 compatibility notes.
4. [`04_reports/`](04_reports/) - editable report source and the print-ready full project and model-evaluation PDFs. The report page design is black and white; result graphs remain in their original colors.
5. [`05_website/`](05_website/) - a source archive of the website and services plus the deployed-site and public-repository links.
6. [`06_hardware/`](06_hardware/) - bill of materials, a full connection diagram, and a hardware assembly report.

## Important result scope

The reported result belongs to the combined **YuNet + SFace + cosine-matching pipeline**. YuNet and SFace are pretrained components; this project did not train them. The saved FEI evaluation does not report standalone face-detection accuracy for YuNet or standalone identity accuracy for SFace. Do not assign the end-to-end result to either component by itself.

Known Top-1 accuracy is **98.6% (493/500)** on the held-out FEI test images. The corresponding known-query error rate is **1.4% (7/500)**. Macro F1 is **99.22%** and unknown FPIR is **0% (0/700)** at the threshold selected on validation. This result is a fixed-image research benchmark; it does not establish performance on the camera, Raspberry Pi 3, or in a care setting.

## Privacy and reproducibility

- The FEI dataset has 2,800 original color images (about 342 MB in this checkout). Its source permits research use and prohibits redistribution or reproduction. The images are kept outside the public repository under the project's ignored `private_data/` folder. A local `fei_original` symlink is created in `02_dataset/` for convenience; do not commit or upload its target.
- ONNX files are local deliverables and remain excluded from the public repository. The pinned downloader and SHA-256 checks are included so the exact model artifacts can be fetched again from OpenCV Zoo.
- No `.env`, Atlas URI, access token, private enrollment export, embedding database, or FEI image is included in the website source archive.
- Raspberry Pi 3 camera and end-to-end response measurements have not been collected yet. Do not report the 51.7 ms laptop CPU p95 as a Pi measurement.

## Public links

See [`05_website/links.txt`](05_website/links.txt). The GitHub repository is public. The Vercel URL is included, but a prior browser login attempt displayed HTTP 500; recheck and fix the live deployment before presenting it as a working public demo.
