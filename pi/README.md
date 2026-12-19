# Raspberry Pi 3 Model B / B+ Setup

This guide targets the project's Raspberry Pi 3 Model B+ with the USB webcam shown in the hardware photos. The Pi website bridge uses the same YuNet detector, SFace recognizer, cosine matcher, and model configuration as the website. It reconnects to Memora over HTTPS after Wi-Fi returns. The browser must be signed in, the Pi paired, and the user must explicitly start live preview or request a one-frame recognition. The Pi keeps its own SQLite database and local audio files.

**Hardware status:** the Pi 3 B+ has enumerated the Sonix USB webcam as `/dev/video0` and the headphone output tone test passed. A successful webcam still capture, website preview, and Pi face-recognition timing have not yet been confirmed. The FEI laptop benchmark is not a Pi benchmark.

## Hardware connections

- The current setup uses a USB UVC webcam -> any Raspberry Pi USB-A port. The webcam appears as `/dev/video0` on the tested image; verify the actual device before enabling the service. A CSI ribbon camera is a separate optional camera and is not required for this USB setup.
- microSD card (16 GB or larger recommended) -> card slot. It contains Raspberry Pi OS, local face embeddings, the optional WAV files, and the ONNX weights.
- Stable 5 V / 2.5 A micro-USB supply -> Pi power input. For a wearable demonstration, use a protected USB power bank with a regulated 5 V output rated for at least 2.5 A; do not connect a bare lithium cell directly to the Pi.
- Wired headphones or an active speaker -> Pi 3.5 mm A/V jack for audio output. The Pi 3 jack is output-only; the USB webcam microphone (if present) is the Pi's audio input. The website's conversation recording uses the microphone on the browser's computer/phone, not the Pi's headphone jack.
- Pi 3 built-in Wi-Fi -> HTTPS access to the Memora website when connected to `Shepl`. Local camera, recognition, and audio functions are independent of Wi-Fi.
- Headband or demonstration mount -> secure the camera, Pi case, headphones, and power bank; add strain relief to the USB and power cables.

The pin-to-port diagram and complete bill of materials are in [`../deliverables/06_hardware/`](../deliverables/06_hardware/) when using the prepared submission package.

## Install Raspberry Pi OS and packages

Use a fresh Raspberry Pi OS Lite 32-bit card for the most compatible Pi 3 setup. Enable the camera in the current OS imaging/setup flow, set Wi-Fi and SSH if needed, then boot and update:

```bash
sudo apt update
sudo apt full-upgrade -y
sudo apt install -y python3-venv python3-pip python3-numpy python3-opencv \
  python3-picamera2 ffmpeg alsa-utils espeak-ng sqlite3 git v4l-utils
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

## Check the USB webcam and headphone output

On the current hardware, use the USB webcam instead of `rpicam-hello` (that command checks only CSI cameras):

```bash
lsusb
v4l2-ctl --list-devices
ls -l /dev/video0 /dev/video1
arecord -l
speaker-test -D hw:0,0 -t sine -f 440 -c 2 -l 1
```

Listen for the short tone in both headphone sides. To see a local still image on the Pi, capture it and copy it to the laptop with `scp`:

```bash
ffmpeg -f v4l2 -video_size 640x480 -i /dev/video0 -frames:v 1 /tmp/memora-camera-check.jpg
```

For an interactive local run, use `.venv/bin/python pi/face_memory_pi.py --usb-camera /dev/video0`. The website bridge opens the same USB device and runs a face match only after a one-frame recognition request.

## Pair the live USB camera with Memora

1. Deploy the updated website and set `PI_CAPTURE_TOKEN` in Vercel. Generate a separate random token of at least 32 characters, then put the identical value in the Pi's private environment file. Keep it out of GitHub and chat.
2. Set the Pi's Wi-Fi to `Shepl` with Raspberry Pi Imager or NetworkManager and confirm it reconnects after reboot. NetworkManager stores the Wi-Fi credentials; do not put them in the service unit.
3. In Memora, sign into the account that will own this shared Pi and open **Recognition**. Memora displays one persistent 16-character pairing code derived from `PI_CAPTURE_TOKEN` and verifies it on the website. The existing Pi bridge does not read or validate this code, so it does not need a script update or a matching code from its terminal log; it only needs to keep running with the same `PI_CAPTURE_TOKEN`. Select **Pair Raspberry Pi** to pair; the account pairing still expires after 15 minutes, and another account must first disconnect the current pairing. Keep the shared secret private and do not replace the code with `123`.
4. Install the sender dependency with `.venv/bin/pip install -r pi/requirements-webrtc.txt`, then run the USB website bridge with `--webrtc`. Press **Start live preview**. The Pi sends video using WebRTC at up to 30 FPS, and Memora displays the received FPS. The Pi keeps full camera resolution for **Capture & recognize**. Test on the same network first. If the browser and Pi cannot connect directly, set `PI_WEBRTC_TURN_URL`, `PI_WEBRTC_TURN_USERNAME`, and `PI_WEBRTC_TURN_PASSWORD` on the website using credentials scoped for your WebRTC relay.
5. For face enrollment, open **People**, enter the person's name and relationship, then choose **Capture and save with Raspberry Pi**. For recognition, press **Recognize with Raspberry Pi**. These buttons capture one frame and return the result to the signed-in account's history. Face images are processed in memory; the saved biometric representation is the face template.

Conversation recording uses the laptop/phone browser microphone after identity confirmation and consent. Saving keeps the original audio and reviewed transcript (when available) in the signed-in account's conversation history with a timestamp; each clip is limited to 4 MB. The Conversations page plays the original audio through the browser device's selected speaker or headphones. **Listen to transcript** uses browser speech synthesis; **Speak transcript on Pi** sends only the transcript to the paired Pi, where `espeak-ng` synthesizes it through the Pi's 3.5 mm audio output. The Pi's 3.5 mm headphone jack is output-only. A microphone built into the USB webcam can be used by Pi software, but it is separate from the browser's microphone permission flow.

## Validate the 2-second requirement

Run at least 30 trials on the actual Pi 3, with the final camera, battery, speaker, distance, lighting, and enrolled gallery. The current `response_ms` log starts after the camera frame is captured and stops after matching, before the `aplay` process is launched; it does not measure camera-capture time or actual acoustic onset. To verify the capstone requirement, add a capture-start marker and measure the first audible reminder (for example, with a microphone/loopback timestamp), then report p95 and maximum from that full end-to-end CSV. Maximum must be <= 2 seconds. Keep the runtime JSON/CSV as component evidence, not as full camera-to-audio proof. Do not use the laptop CPU chart as Pi proof.

Test offline operation separately: disconnect Wi-Fi and confirm the local Pi functions still work with locally enrolled templates. The separate device-event sync endpoint does not carry camera frames, face embeddings, or names; the WebRTC preview sends video only during the active preview session.

## Auto-start after connecting to Shepl Wi-Fi

Install the code in `/opt/face-memory`, create a Python environment that can use OS OpenCV packages, and install the pinned model files. Then create a private file for the Pi's `dementia` account (replace the URL only if your production domain differs):

```bash
sudo install -m 600 /dev/null /etc/face-memory-pi-dementia.env
sudo nano /etc/face-memory-pi-dementia.env
```

Put these settings in that file, using the exact same `PI_CAPTURE_TOKEN` value configured in Vercel:

```dotenv
FACE_MEMORY_SYNC_URL=https://dementia-face-memory-capstone.vercel.app
PI_CAPTURE_TOKEN=PASTE_THE_SAME_RANDOM_TOKEN_AS_VERCEL
```

Install and start the per-user service template:

```bash
sudo cp /opt/face-memory/pi/systemd/face-memory-pi.service /etc/systemd/system/face-memory-pi@.service
sudo systemctl daemon-reload
sudo systemctl enable --now face-memory-pi@dementia.service
sudo systemctl status face-memory-pi@dementia.service
sudo journalctl -u face-memory-pi@dementia.service -f
```

The daemon starts after the network is online and restarts if Wi-Fi or the website is temporarily unreachable. A previously installed runner may still print its older rotating diagnostic code; Memora does not use that log code. The existing runner continues to reconnect whenever `Shepl` Wi-Fi returns. Live frames still require the signed-in account holder to start preview in Memora. To stop and disable it:

```bash
sudo systemctl disable --now face-memory-pi@dementia.service
```

## Raspberry Pi references

- Raspberry Pi recommends a 5 V / 2.5 A micro-USB supply for Raspberry Pi 3: [Getting started / power supplies](https://www.raspberrypi.com/documentation/computers/getting-started.html).
- Camera software uses the current `libcamera` stack and Picamera2: [Camera software and installation](https://www.raspberrypi.com/documentation/accessories/camera-software.html).
- Board details and ports: [Raspberry Pi computer hardware](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html).
- Raspberry Pi OS imaging and 32-bit images: [Raspberry Pi OS](https://www.raspberrypi.com/documentation/computers/os.html).
