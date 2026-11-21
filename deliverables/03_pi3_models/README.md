# Raspberry Pi 3 Model Files

## Inference artifacts

The local folder `models/` contains the exact `.onnx` files used by this implementation. The public archive omits the weight binaries; run its pinned `models/download_models.py` script to fetch and checksum-verify them.

| File | Component | File type | SHA-256 |
|---|---|---|---|
| `face_detection_yunet_2023mar.onnx` | YuNet face detection and landmarks | ONNX | `8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4` |
| `face_recognition_sface_2021dec.onnx` | SFace face embeddings | ONNX | `0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79` |

OpenCV's `FaceDetectorYN` and `FaceRecognizerSF` load these ONNX artifacts. The pinned download-and-checksum script is `models/download_models.py`; it can reproduce the two files if they are omitted or need to be refreshed. The source revision, license texts, and model provenance are recorded in `models/MODELS.md`.

## Raspberry Pi 3 support status

The artifact format and the application code are compatible with the OpenCV ONNX inference path. The exact Raspberry Pi 3 OS/OpenCV build, camera capture, memory use, frame rate, and response time still require a physical-device check. Before use, run the API availability check in [`pi/README.md`](../../pi/README.md); both face APIs must be present. The current project does not claim that the two-second response requirement has been met on Pi 3.

The current runtime threshold is `0.45` and remains provisional. The benchmark threshold `0.57770098` is documented separately and was measured on FEI still images, not the Pi camera.

## Model results

The FEI numbers are for the combined YuNet + SFace + cosine-matcher pipeline. This evaluation did not compute standalone accuracy, precision/recall, or detection-rate metrics for either pretrained model independently. Those cells are explicitly marked `not_individually_measured` in `../01_results/model_component_summary.csv`.
