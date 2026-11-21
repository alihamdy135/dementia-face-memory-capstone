# Raspberry Pi 3 Hardware and Assembly Report

## Target

Raspberry Pi 3 Model B or B+ running the current Raspberry Pi OS Lite 32-bit image, with local camera capture, YuNet/SFace inference, SQLite templates, and spoken WAV reminders. Confirm the exact board model/revision before buying a camera cable or case. The Pi 3 camera/OpenCV/latency flow has not been measured on physical hardware.

## Core bill of materials

See [`BOM.csv`](BOM.csv) for quantities and roles. Required items: Raspberry Pi 3 Model B/B+, 15-pin CSI camera module and ribbon, 16 GB or larger microSD card, regulated 5 V / 2.5 A micro-USB supply for bench work, protected power bank for a wearable demo, powered/active 3.5 mm speaker, case, headband/camera mount, and cable strain relief. The Pi 3 includes Wi-Fi; no USB Wi-Fi adapter is required.

## Wiring from end to end

1. Insert the microSD card with Raspberry Pi OS and project runtime into the Pi card slot.
2. With power disconnected, connect the 15-pin camera ribbon to the CSI `CAMERA` connector. Check ribbon contacts and connector latch orientation.
3. Connect the active speaker's 3.5 mm analog input to the Pi A/V jack. The speaker requires its own powered amplifier; do not connect a raw speaker driver directly.
4. For a stationary test, connect the 5 V / 2.5 A micro-USB adapter. For wearable trials, use a protected power bank with regulated 5 V output rated for at least 2.5 A and a short cable. Do not connect an unprotected Li-ion cell directly to the Pi.
5. Boot the Pi and check the CSI camera with `rpicam-hello --list-cameras`. Check that OpenCV exposes both `FaceDetectorYN` and `FaceRecognizerSF`.
6. Download and SHA-256 verify the two ONNX models. Import a selected person's private embedding export, copy their caregiver-approved WAV file, and test one still image before enabling continuous camera scans.
7. Test recognition and playback with Wi-Fi off. Wi-Fi reconnect is optional and only synchronizes the allowed device events.

## Functional signal flow

Camera frame -> YuNet detection and landmarks -> SFace face embedding -> local cosine matcher using the local gallery -> accepted identity or safe abstention -> local SQLite record and caregiver-recorded WAV playback. The Pi retains its enrolled templates and audio locally. The cloud website is not in the real-time recognition loop. User enrollment reaches the Pi through a private JSON export transferred by a trusted local method.

## Software components

- Raspberry Pi OS Lite 32-bit and Python from OS packages.
- `python3-picamera2` / `libcamera` for CSI camera frames.
- OpenCV with both `FaceDetectorYN` and `FaceRecognizerSF` APIs, plus NumPy.
- ONNX: YuNet face detector and SFace recognizer, pinned and hash-checked by `download_models.py`.
- Python standard library SQLite for local gallery/events.
- `alsa-utils` (`aplay`) for playback of local WAV reminders.
- Optional network sync to the website only when Wi-Fi is available.

## Performance verification still required

The FEI benchmark exceeds the 80% target on held-out still images. It is not a Pi camera benchmark. Measure known accuracy, unknown false accepts, no-face handling, and end-to-end frame-to-audio latency on the final board. The current Pi `response_ms` starts after capture and ends after matching, before `aplay` launches; it excludes camera capture and actual acoustic onset. Add a capture-start marker and measure first audible output for at least 30 trials. The two-second requirement passes only if maximum frame-to-audio time is <=2 seconds in the documented test protocol. The laptop p95 image-only measurement is not evidence of this.

## Board references

Raspberry Pi specifies a 5 V / 2.5 A Micro USB supply for Pi 3. See the official [power guide](https://www.raspberrypi.com/documentation/computers/getting-started.html), [camera/Picamera2 guide](https://www.raspberrypi.com/documentation/accessories/camera-software.html), [computer hardware reference](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html), and [OS guide](https://www.raspberrypi.com/documentation/computers/os.html).
