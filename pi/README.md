# Raspberry Pi 3 Model B / B+ Setup

This guide targets a Raspberry Pi 3 Model B or Model B+ as the offline demo device. The application uses the same YuNet detector, SFace recognizer, cosine matcher, and model configuration as the website. The Pi keeps its own SQLite database and caregiver-approved WAV reminders. It does not require MongoDB or an internet connection for local identification and playback.

**Hardware status:** the code and wiring plan target Pi 3, but no latency or camera result has been measured on the actual Pi 3 board yet. The FEI laptop benchmark is not a Pi benchmark. Confirm the exact board revision and the OpenCV build before presenting the live demo.

## Hardware connections

- Camera module with a 15-pin CSI ribbon -> Pi `CAMERA` connector. Power off before opening the connector latch; align the ribbon contacts with the board markings.
- microSD card (16 GB or larger recommended) -> card slot. It contains Raspberry Pi OS, local face embeddings, the optional WAV files, and the ONNX weights.
- Stable 5 V / 2.5 A micro-USB supply -> Pi power input. For a wearable demonstration, use a protected USB power bank with a regulated 5 V output rated for at least 2.5 A; do not connect a bare lithium cell directly to the Pi.
- Powered/active mini speaker with a 3.5 mm analog input -> Pi 3.5 mm A/V jack. The speaker needs its own amplifier/power; do not connect a bare passive speaker directly.
- Pi 3 built-in Wi-Fi -> optional device-event sync. Recognition and audio remain local when Wi-Fi is unavailable.
- Headband or demonstration mount -> secure the camera, Pi case, speaker, and power bank; add cable strain relief and keep the camera ribbon from bending sharply.

The pin-to-port diagram and complete bill of materials are in [`../deliverables/06_hardware/`](../deliverables/06_hardware/) when using the prepared submission package.

## Install Raspberry Pi OS and packages

Use a fresh Raspberry Pi OS Lite 32-bit card for the most compatible Pi 3 setup. Enable the camera in the current OS imaging/setup flow, set Wi-Fi and SSH if needed, then boot and update:

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y python3-venv python3-pip python3-numpy python3-opencv \
  python3-picamera2 ffmpeg alsa-utils sqlite3 git
```

Check that the installed OpenCV exposes both required face APIs before downloading or running anything:

```bash
python3 - <<'PY'
import cv2
print("OpenCV", cv2.__version__)
print("FaceDetectorYN", hasattr(cv2, "FaceDetectorYN") or hasattr(cv2, "FaceDetectorYN_create"))
print("FaceRecognizerSF", hasattr(cv2, "FaceRecognizerSF") or hasattr(cv2, "FaceRecognizerSF_create"))
PY
```

Both face API checks must print `True`. If a Raspberry Pi OS package does not expose them, use a compatible OpenCV build that includes the required `objdetect` and `face` modules; keep it aligned with the Pi's Python, OS architecture, and NumPy ABI. This build choice still needs validation on the actual board.

Put the project in `/opt/face-memory`, then create a virtual environment that can see the OS-managed camera/OpenCV packages:

```bash
cd /opt/face-memory
python3 -m venv --system-site-packages .venv
```

The Pi runtime imports the project code directly from this checkout. Avoid installing an unrelated pip OpenCV wheel over the OS camera/OpenCV packages. The ONNX model loader and SHA-256 checks are in `face_memory_system/models/download_models.py`:

```bash
python3 face_memory_system/models/download_models.py
```

The required model files are:

- `face_memory_system/models/face_detection_yunet_2023mar.onnx`
- `face_memory_system/models/face_recognition_sface_2021dec.onnx`

The model format is ONNX and the Pi code loads both files with OpenCV's DNN-based face APIs. The CPU and memory cost on Pi 3 has not been measured yet.

## Transfer a person and test one image

In the website, open a person's card and select **Export to Pi**. Transfer the private JSON file to the Pi through a trusted local method. It contains face embeddings and a person record; do not commit or publicly share it.

```bash
.venv/bin/python pi/face_memory_pi.py \
  --import-person /path/to/pi-person-<id>.json \
  --image /path/to/consented-test-image.jpg
```

The Pi runs with an SQLite file under `~/.local/share/face-memory/`. Repeating the import replaces that person's local templates. For the initial integration test, use an image with exactly one consented face.

## Connect the camera and speaker

List the camera, then run a low-resolution CSI camera stream:

```bash
rpicam-hello --list-cameras
.venv/bin/python pi/face_memory_pi.py --camera --scan-interval 1.0 --cooldown 12
```

The Pi takes a frame, detects one face, creates an SFace embedding, compares it with the local gallery, and plays the WAV named for the matched person. The optional audio file path is `~/.local/share/face-memory/audio/<personId>.wav`. Record it with caregiver approval and test volume before the demo.

## Capture from the website

On the Recognize screen, select **Recognize with Raspberry Pi**. The Raspberry Pi waits for a request, takes one frame with the CSI camera, matches it locally and speaks the result through the Pi audio output. It returns the recognition result to the signed-in owner's website history. The photo stays in memory on the Pi. In **People**, enter the name and relationship, then select **Capture and save with Raspberry Pi**. The Pi generates a face template from one clear face and sends only that template. The next website-triggered recognition uses the updated profiles for that account. This mode uses the existing camera and earphones or a powered speaker.

1. Set the same randomly generated `PI_CAPTURE_TOKEN` of at least 32 characters on the Next.js server and in the device's private environment. Set `FACE_MEMORY_SYNC_URL` on the Pi to the HTTPS website origin.
2. Install the Pi dependencies from this guide and `espeak-ng`, then start the runner from its checkout with the private environment loaded.
3. Open **Recognize** or **People** while signed in. Copy the short-lived code from the Pi terminal and choose **Pair Raspberry Pi**. Any account can pair when the Pi is free. The pairing lasts 15 minutes. Select **Disconnect Raspberry Pi** when done so another account can use a fresh code. Website mode uses the paired account's enrolled templates. Manual exports are only needed for offline recognition.

```bash
cd ~/face-memory
python3 -u pi/face_memory_pi.py --camera --website
```

A known match plays the person's WAV when present, or speaks the name and relationship. Unrecognized, uncertain, or empty frames get a generic spoken response. For conversations, confirm the match in the browser and allow the microphone on the phone or computer after everyone being recorded consents. A working transcription service is required to save a reviewed transcript.

## Validate the 2-second requirement

Run at least 30 trials on the actual Pi 3, with the final camera, battery, speaker, distance, lighting, and enrolled gallery. The current `response_ms` log starts after the camera frame is captured and stops after matching, before the `aplay` process is launched; it does not measure camera-capture time or actual acoustic onset. To verify the capstone requirement, add a capture-start marker and measure the first audible reminder (for example, with a microphone/loopback timestamp), then report p95 and maximum from that full end-to-end CSV. Maximum must be <= 2 seconds. Keep the runtime JSON/CSV as component evidence, not as full camera-to-audio proof. Do not use the laptop CPU chart as Pi proof.

Test offline operation separately: disconnect Wi-Fi, identify an enrolled face, play its WAV, and confirm the app continues to return unknown/no-face outcomes safely. Reconnect Wi-Fi and confirm only queued device status, unknown-result status, and response time are synced. The Pi does not upload images, face embeddings, or names through the event-sync endpoint.

## Optional event sync and systemd

Create `/etc/face-memory-pi.env` with file permissions `0600`:

```dotenv
FACE_MEMORY_PI_DB=/home/pi/.local/share/face-memory/face-memory.sqlite3
FACE_MEMORY_PI_AUDIO_DIR=/home/pi/.local/share/face-memory/audio
FACE_MEMORY_DEVICE_ID=pi3-capstone-demo
FACE_MEMORY_SYNC_URL=https://dementia-face-memory-capstone.vercel.app
FACE_MEMORY_DEVICE_TOKEN=configure-a-unique-device-sync-token-on-the-server
```

Set a unique device token in the server environment; do not paste an actual token into this file in the public repository. Install the systemd unit from `pi/systemd/face-memory-pi.service`, update its `User=` and paths for the chosen account, and then run:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now face-memory-pi
sudo systemctl status face-memory-pi
sudo journalctl -u face-memory-pi -f
```

## Raspberry Pi references

- Raspberry Pi recommends a 5 V / 2.5 A micro-USB supply for Raspberry Pi 3: [Getting started / power supplies](https://www.raspberrypi.com/documentation/computers/getting-started.html).
- Camera software uses the current `libcamera` stack and Picamera2: [Camera software and installation](https://www.raspberrypi.com/documentation/accessories/camera-software.html).
- Board details and ports: [Raspberry Pi computer hardware](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html).
- Raspberry Pi OS imaging and 32-bit images: [Raspberry Pi OS](https://www.raspberrypi.com/documentation/computers/os.html).
