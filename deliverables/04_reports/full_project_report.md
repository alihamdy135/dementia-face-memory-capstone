# Memento Capstone - Full Project and Evaluation Report

## Executive result

The current prototype combines YuNet face detection, SFace embedding extraction, cosine-similarity matching, a Next.js website/API, a FastAPI model service, MongoDB account data, and an offline Raspberry Pi runtime. The FEI test benchmark measured **98.6% Known Top-1 accuracy (493/500)**, **1.4% known-query error (7/500)**, **99.22% macro F1**, and **0% unknown FPIR (0/700)** at a threshold selected on separate validation data.

This is a reproducible still-image benchmark, not proof of camera or Raspberry Pi 3 performance. It meets the capstone's >=80% accuracy target on this dataset split only. Live response <=2 seconds and live-camera accuracy are not yet established. The offline path is implemented in code but must be demonstrated on the actual hardware before marking the offline requirement as verified.

## Project requirements and verification state

| Requirement | Evidence in this handoff | Status |
|---|---|---|
| Identification accuracy >= 80% | FEI known Top-1 98.6% (493/500) | Met on the fixed FEI test split; not generalized to camera use |
| Response time <= 2 seconds | Local Linux x86-64 image-processing p95 51.7 ms | Pi/camera/audio requirement remains unverified |
| Offline functionality | Local Pi code uses local ONNX models, SQLite embeddings, and caregiver-recorded WAV files | Implemented in code; needs Pi 3 camera/audio/offline demonstration |
| Confidence threshold | FEI validation threshold 0.57770098; app default threshold 0.45 | Benchmark threshold locked; app threshold remains provisional |
| Unknown-person rejection | Test FPIR 0% (0/700) at benchmark threshold | Met on the fixed FEI test split |

## Model pipeline and model-level evidence

1. **YuNet (`face_detection_yunet_2023mar.onnx`)** receives a color frame and detects one face plus five alignment landmarks.
2. **SFace (`face_recognition_sface_2021dec.onnx`)** aligns the detected face and returns a normalized embedding.
3. **Cosine matcher** compares the embedding with enrolled templates, applies a similarity threshold and a minimum top-score margin, then returns a match or abstains.

YuNet and SFace are pretrained components; there is no project-specific training stage or trained checkpoint. The benchmark evaluates the complete detection + embedding + matching decision. It does **not** report standalone YuNet detection accuracy or standalone SFace identification accuracy. In particular, the reported 98.6% must not be described as an independent result for each file.

## Dataset and test protocol

The benchmark uses 2,800 FEI images of 200 identities. One hundred identities are enrolled, each with four gallery images, five validation queries, and five test queries. Fifty separate identities are used only for validation as unknown people; another 50 separate identities are used only for test unknowns, with 14 images per unknown identity. The test contains 500 known and 700 unknown queries. Split seed: `20261108`.

Exact duplicate files were grouped, and within-person near-duplicate images were kept in the same split. FEI does not publish camera/lens metadata or capture-session IDs, so no session IDs were invented. This is an image-level benchmark. Source images, archives, and manifests remain local because the FEI source permits research use but prohibits redistribution or reproduction.

## Test results

| Metric | Result | Interpretation |
|---|---:|---|
| Known Top-1 accuracy | **98.6% (493/500)** | Seven known test queries did not return the correct identity |
| Known-query error rate | **1.4% (7/500)** | Complement of known Top-1 for known test queries |
| Macro F1 | **99.225%** | Macro average across 100 enrolled identities plus Unknown |
| Unknown FPIR | **0% (0/700)** | No test unknown query was assigned to an enrolled identity |
| Gallery encoding failures | 6/400 | Failed detection/encoding templates were excluded from the searchable gallery |
| Known test detection/encoding failures | 7/500 | Counted among known identification failures |
| Unknown test detection/encoding failures | 9/700 | No identity was assigned when encoding failed |
| Test query count | 1,200 | 500 known + 700 unknown |

The threshold was selected on validation at `0.577700983985554` while respecting a maximum 5% unknown FPIR constraint, then locked before test. Validation results were Known Top-1 98.4%, Macro F1 99.02%, and Unknown FPIR 1/700 (0.14%). The app's production/default threshold is still `0.45`; it is not the FEI calibration.

## Latency and hardware requirement

The benchmark chart reports local Linux x86-64 CPU image processing (test p95 51.7 ms). It does not measure CSI camera frame capture, wearable lighting and motion, sound playback start, or Raspberry Pi 3. The Pi runtime's current `response_ms` begins after frame capture and ends after matching, before `aplay` is launched; it does not measure frame-capture time or actual acoustic onset. Therefore neither number establishes the capstone's maximum two-second response requirement. Run at least 30 trials on the final Pi 3/camera/speaker setup with a capture-start marker and a measured first-audio-onset timestamp, then report p95 and maximum with the board, OS, OpenCV version, camera distance, lighting, and gallery size.

## Website and data flow

The website provides private per-account people, relationship notes, enrollment, recognition history, conversation notes, camera snapshots, and a Pi export. The Next.js app and API use MongoDB Atlas for accounts/memories. The private FastAPI service runs YuNet/SFace for online website requests. On Pi, recognition uses local ONNX files and SQLite; the user transfers a selected person export to the Pi through a trusted local method. Device sync uploads status/unknown-result/response-time events only and does not upload face images, embeddings, or names.

The recorded production URL and public repository are in [`../05_website/links.txt`](../05_website/links.txt). The URL was deployed in Vercel, but a prior browser sign-in attempt returned HTTP 500; check server environment/database settings and run a fresh smoke test before calling it available to public users.

## Hardware and offline plan

The reference target is Raspberry Pi 3 Model B/B+. The core wiring uses a 15-pin CSI camera ribbon, a powered speaker on the 3.5 mm A/V jack, microSD storage, and a stable 5 V / 2.5 A micro-USB supply (or a protected power bank with equivalent regulated output for the wearable demo). Built-in Wi-Fi is optional and used only for sync. The diagram and itemized BOM are in [`../06_hardware/`](../06_hardware/).

## Figures and reproduction

The result plots are generated with Python and Matplotlib by `../01_results/plot_fei_poster.py`; the original colors are preserved. This PDF uses black/white text, rules, and tables. The figures remain in their original colors. `../01_results/results.csv` and `../01_results/poster_report.json` contain the public aggregate values.

## Limitations and next steps

- Collect consented, target-camera images with recorded sessions and balanced distances, angles, lighting, and occlusion. Use subject-disjoint and session-aware splits.
- Recalibrate the operating threshold on validation data only, lock it, then evaluate on one untouched test split.
- Measure end-to-end latency and offline behavior on the exact Raspberry Pi 3 model and OpenCV build.
- Repair/recheck the live deployment's HTTP 500 before sharing the URL as an operational demo.
- Continue to require caregiver confirmation; this prototype is not a clinical or safety device.

## References

- FEI Face Database: https://fei.edu.br/~cet/facedatabase.html
- OpenCV Zoo YuNet: https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet
- OpenCV Zoo SFace: https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface
- Raspberry Pi 3 power guidance: https://www.raspberrypi.com/documentation/computers/getting-started.html
- Raspberry Pi camera/Picamera2 guidance: https://www.raspberrypi.com/documentation/accessories/camera-software.html
