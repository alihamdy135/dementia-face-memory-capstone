#!/usr/bin/env python3
"""Build the local/public-safe capstone handoff package and its reports."""

from __future__ import annotations

import csv
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import textwrap
import zipfile

from PIL import Image, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as PDFImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
OUT = Path(__file__).resolve().parent
FIG_SOURCE = ROOT / "reports/public/fei_poster_figures"
MODEL_SOURCE = ROOT / "face_memory_system/models"
REPORT = ROOT / "reports/public/poster_report.json"
REPO_URL = "https://github.com/alihamdy135/dementia-face-memory-capstone"
DEPLOY_URL = "https://dementia-face-memory-capstone.vercel.app"

COLOR = {
    "ink": "#242035",
    "paper": "#FBFAF8",
    "violet": "#6B4BA8",
    "violet_light": "#EEE8F8",
    "gold": "#D89A4B",
    "gold_light": "#F7EADB",
    "blue": "#54789B",
    "blue_light": "#E6EEF4",
    "muted": "#645E70",
    "line": "#B9B4C0",
}


def ensure_dirs() -> None:
    for name in (
        "01_results/figures_color",
        "02_dataset",
        "03_pi3_models/models",
        "04_reports",
        "05_website",
        "06_hardware",
    ):
        (OUT / name).mkdir(parents=True, exist_ok=True)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def copy_results_and_models() -> None:
    result_dir = OUT / "01_results"
    figs = result_dir / "figures_color"
    for filename in ("poster_metrics.csv", "poster_report.json"):
        shutil.copy2(ROOT / "reports/public" / filename, result_dir / filename)
    shutil.copy2(FIG_SOURCE / "plot_fei_poster.py", result_dir / "plot_fei_poster.py")
    for source in sorted(FIG_SOURCE.glob("*.png")) + sorted(FIG_SOURCE.glob("*.svg")):
        shutil.copy2(source, figs / source.name)
    for name in ("confusion_matrix.svg", "accuracy_fpir_threshold.svg"):
        source = ROOT / "reports/public" / name
        shutil.copy2(source, figs / name)
        png = figs / (Path(name).stem + ".png")
        subprocess.run(
            ["magick", "-background", "white", str(source), "-resize", "1800x", "-alpha", "remove", str(png)],
            check=True,
        )

    summary = json.loads(REPORT.read_text(encoding="utf-8"))
    test = summary["test"]
    model = summary["model"]
    metrics = [
        ("known_top1_accuracy", test["known_top1_accuracy"], "test", "493 correct / 500 known queries"),
        ("known_query_error_rate", 1 - test["known_top1_accuracy"], "test", "7 incorrect / 500 known queries"),
        ("macro_f1", test["macro_f1"], "test", "100 enrolled identities plus Unknown"),
        ("unknown_fpir", test["unknown_fpir"], "test", "0 false accepts / 700 unknown queries"),
        ("selected_threshold", model["threshold"], "validation", "Locked before the test split"),
        ("minimum_match_margin", model["min_margin"], "configuration", "Cosine-score gap"),
        ("local_cpu_processing_p95_ms", 51.7, "test local x86_64", "Image processing only; not camera-to-audio or Pi latency"),
        ("pi3_end_to_end_latency_ms", "", "not measured", "Measure on the actual Pi 3 with the target camera and speaker"),
    ]
    with (result_dir / "results.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["metric", "value", "split_or_status", "notes"])
        writer.writerows(metrics)

    with (result_dir / "model_component_summary.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["component", "artifact", "role", "standalone_metrics", "end_to_end_pipeline_result"])
        writer.writerow(["YuNet", "face_detection_yunet_2023mar.onnx", "Face detection and landmarks", "not_individually_measured", "part of YuNet + SFace test pipeline: known Top-1 98.6%; macro F1 99.22%; unknown FPIR 0%"])
        writer.writerow(["SFace", "face_recognition_sface_2021dec.onnx", "Face alignment and embedding extraction", "not_individually_measured", "part of YuNet + SFace test pipeline: known Top-1 98.6%; macro F1 99.22%; unknown FPIR 0%"])
        writer.writerow(["Identity matcher", "cosine threshold + minimum margin", "Open-set identity decision and abstention", "not evaluated as a separately trained model", "known Top-1 98.6% (493/500); known error 1.4%; macro F1 99.22%; unknown FPIR 0% (0/700)"])

    local_dataset = OUT / "02_dataset/fei_original"
    if not local_dataset.exists() and not local_dataset.is_symlink():
        local_dataset.symlink_to(ROOT / "private_data/fei_original", target_is_directory=True)

    model_dst = OUT / "03_pi3_models/models"
    for filename in ("face_detection_yunet_2023mar.onnx", "face_recognition_sface_2021dec.onnx"):
        source = MODEL_SOURCE / filename
        if not source.is_file():
            raise FileNotFoundError(f"Missing local ONNX model: {source}")
        shutil.copy2(source, model_dst / filename)
    for filename in ("MODELS.md", "download_models.py", "LICENSE-YUNET.txt", "LICENSE-SFACE.txt"):
        shutil.copy2(MODEL_SOURCE / filename, model_dst / filename)
    shutil.copy2(ROOT / "pi/requirements-pi.txt", OUT / "03_pi3_models/requirements-pi.txt")
    shutil.copy2(ROOT / "pi/README.md", OUT / "03_pi3_models/PI3_SETUP.md")


def zip_website_source() -> None:
    dest = OUT / "05_website/website_source.zip"
    files: list[Path] = []
    root_files = (
        ".env.example", ".gitignore", "README.md", "package.json", "package-lock.json",
        "tsconfig.json", "next.config.ts", "docker-compose.yml", "vercel.json",
    )
    for item in root_files:
        path = ROOT / item
        if path.is_file():
            files.append(path)
    selected_dirs = (
        "app", "web", "docs", "pi", "face_memory_system/src", "face_memory_system/config",
        "face_memory_system/examples", "face_memory_system/scripts", "face_memory_system/tests",
        "public/hardware",
    )
    for name in selected_dirs:
        directory = ROOT / name
        if directory.exists():
            files.extend(p for p in directory.rglob("*") if p.is_file())
    selected_model_files = (
        "face_memory_system/README.md", "face_memory_system/Dockerfile", "face_memory_system/pyproject.toml",
        "face_memory_system/requirements.txt", "face_memory_system/models/MODELS.md",
        "face_memory_system/models/download_models.py", "face_memory_system/models/LICENSE-YUNET.txt",
        "face_memory_system/models/LICENSE-SFACE.txt",
        "face_memory_system/examples/manifest_template.csv",
    )
    files.extend(ROOT / p for p in selected_model_files if (ROOT / p).is_file())
    for item in ("scripts/generate_memora_qr.mjs", "public/memora-qr.png"):
        if (ROOT / item).is_file():
            files.append(ROOT / item)

    denied_parts = {".git", ".next", ".venv", "venv", "node_modules", "__pycache__", "private_data", "uploads", "output", "reports", "deliverables"}
    denied_suffixes = {".onnx", ".pdf", ".zip", ".sqlite3", ".db", ".jpg", ".jpeg", ".png", ".webp", ".wav", ".mp3", ".m4a", ".pyc"}
    safe_files: dict[str, Path] = {}
    for path in files:
        rel = path.relative_to(ROOT)
        if any(part in denied_parts or part.endswith(".egg-info") for part in rel.parts):
            continue
        public_site_image = (
            rel.as_posix() == "public/memora-qr.png"
            or (len(rel.parts) >= 2 and rel.parts[:2] == ("public", "hardware"))
        )
        if (path.name.startswith(".env") and path.name != ".env.example") or (
            path.suffix.lower() in denied_suffixes and not public_site_image
        ):
            continue
        if path.is_symlink():
            continue
        safe_files[rel.as_posix()] = path

    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as archive:
        for rel, path in sorted(safe_files.items()):
            archive.write(path, f"memora-capstone/{rel}")
    (OUT / "05_website/website_source_sha256.txt").write_text(
        f"{sha256(dest)}  website_source.zip\n", encoding="utf-8"
    )
    (OUT / "05_website/website_source_manifest.txt").write_text(
        "Included source paths:\n" + "\n".join(sorted(safe_files)) + "\n\nExcluded by design: .env, private data, FEI images/manifests, ONNX weights, databases, uploads, build outputs, and original source PDFs/ZIPs.\n",
        encoding="utf-8",
    )


def zip_public_package() -> None:
    """Create a redistributable archive without FEI data or local model weights."""
    dest = OUT / "capstone_deliverables_public.zip"
    with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(OUT.rglob("*")):
            if not path.is_file() or path.is_symlink():
                continue
            rel = path.relative_to(OUT)
            if path == dest or path.name == "public_package_sha256.txt" or path.suffix.lower() in {".onnx", ".pyc", ".db", ".sqlite3", ".wav", ".jpg", ".jpeg"} or path.name.startswith(".env"):
                continue
            if path.suffix.lower() == ".png" and rel.as_posix() not in {
                "05_website/Memora-Website-QR.png",
                "06_hardware/wiring_diagram.png",
            }:
                continue
            if rel.as_posix() == "04_reports/model_evaluation_report_bw.pdf":
                continue
            if any(part in {".git", ".next", ".venv", "node_modules", "private_data"} for part in rel.parts):
                continue
            archive.write(path, f"deliverables/{rel.as_posix()}")
    (OUT / "public_package_sha256.txt").write_text(
        f"{sha256(dest)}  capstone_deliverables_public.zip\n", encoding="utf-8"
    )


def font(path: str, size: int) -> ImageFont.FreeTypeFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    ]
    bold_candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf",
    ]
    for candidate in (bold_candidates if path == "bold" else candidates):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, size)
    return ImageFont.load_default()


def make_diagram() -> Path:
    path = OUT / "06_hardware/wiring_diagram.png"
    width, height = 2200, 1400
    image = Image.new("RGB", (width, height), COLOR["paper"])
    draw = ImageDraw.Draw(image)
    title_font, section_font, body_font, small_font = font("bold", 54), font("bold", 34), font("normal", 26), font("normal", 21)

    def box(rect, fill, outline, radius=30, width=4):
        draw.rounded_rectangle(rect, radius, fill=fill, outline=outline, width=width)

    def lines_at(x, y, lines, font_obj, fill, spacing=12):
        for line in lines:
            draw.text((x, y), line, font=font_obj, fill=fill)
            y += font_obj.size + spacing
        return y

    def arrow(points, color, width=12, dashed=False):
        if dashed:
            for (x1, y1), (x2, y2) in zip(points, points[1:]):
                dx, dy = x2-x1, y2-y1
                total = max(abs(dx), abs(dy))
                if total == 0:
                    continue
                for pos in range(0, total, 42):
                    end = min(pos+22, total)
                    sx, sy = x1 + dx*pos/total, y1 + dy*pos/total
                    ex, ey = x1 + dx*end/total, y1 + dy*end/total
                    draw.line((sx, sy, ex, ey), fill=color, width=width)
        else:
            draw.line(points, fill=color, width=width, joint="curve")
        x1, y1 = points[-2]
        x2, y2 = points[-1]
        if abs(x2-x1) >= abs(y2-y1):
            direction = 1 if x2 >= x1 else -1
            head = [(x2, y2), (x2-26*direction, y2-20), (x2-26*direction, y2+20)]
        else:
            direction = 1 if y2 >= y1 else -1
            head = [(x2, y2), (x2-20, y2-26*direction), (x2+20, y2-26*direction)]
        draw.polygon(head, fill=color)

    draw.text((80, 45), "Raspberry Pi 3 Wearable Connection Diagram", font=title_font, fill=COLOR["ink"])
    draw.text((84, 116), "Offline recognition and spoken reminders; network sync is optional", font=body_font, fill=COLOR["muted"])

    # Power source.
    box((90, 190, 610, 410), COLOR["gold_light"], COLOR["gold"])
    draw.text((130, 220), "Protected power bank", font=section_font, fill=COLOR["ink"])
    lines_at(130, 280, ["Regulated 5 V output", "Rated for at least 2.5 A", "USB-A -> micro-USB cable"], body_font, COLOR["ink"], 8)

    # Camera.
    box((90, 585, 610, 870), COLOR["violet_light"], COLOR["violet"])
    draw.text((130, 615), "CSI camera module", font=section_font, fill=COLOR["ink"])
    lines_at(130, 675, ["15-pin ribbon cable", "to Pi CAMERA / CSI port", "Power off before reseating"], body_font, COLOR["ink"], 8)

    # Main Pi device.
    box((700, 335, 1510, 1050), COLOR["blue_light"], COLOR["blue"], radius=42, width=7)
    draw.text((785, 375), "Raspberry Pi 3 Model B / B+", font=section_font, fill=COLOR["ink"])
    draw.text((790, 445), "ON DEVICE - WORKS OFFLINE", font=small_font, fill=COLOR["violet"])
    lines_at(790, 500, [
        "YuNet face detection (ONNX)",
        "SFace embedding (ONNX)",
        "Cosine match + confidence threshold",
        "SQLite templates + local WAV reminders",
    ], body_font, COLOR["ink"], 18)

    # Ports and their labels.
    box((670, 485, 750, 555), COLOR["gold"], COLOR["gold"], radius=12, width=2)
    draw.text((764, 493), "micro-USB power", font=small_font, fill=COLOR["ink"])
    box((670, 665, 750, 735), COLOR["violet"], COLOR["violet"], radius=12, width=2)
    draw.text((764, 673), "15-pin CSI CAMERA", font=small_font, fill=COLOR["ink"])
    box((1465, 665, 1545, 735), COLOR["violet"], COLOR["violet"], radius=12, width=2)
    draw.text((1288, 750), "3.5 mm A/V audio", font=small_font, fill=COLOR["ink"])
    box((1010, 1010, 1190, 1085), COLOR["blue"], COLOR["blue"], radius=12, width=2)
    draw.text((960, 1095), "microSD: OS + models + local DB", font=small_font, fill=COLOR["ink"])

    # Peripheral and network blocks.
    box((1630, 585, 2120, 870), COLOR["gold_light"], COLOR["gold"])
    draw.text((1670, 615), "Powered speaker", font=section_font, fill=COLOR["ink"])
    lines_at(1670, 675, ["3.5 mm analog input", "Use active/amplified speaker", "Do not attach bare speaker"], body_font, COLOR["ink"], 8)
    box((1630, 1010, 2120, 1275), "#F2EFF6", COLOR["violet"])
    draw.text((1670, 1040), "Website / backend", font=section_font, fill=COLOR["ink"])
    lines_at(1670, 1100, ["Optional built-in Wi-Fi sync", "Status / unknown / timing only", "No live images or embeddings"], body_font, COLOR["ink"], 8)

    # Physical paths.
    arrow([(610, 300), (650, 300), (650, 520), (700, 520)], COLOR["gold"], 12)
    arrow([(610, 720), (650, 720), (650, 700), (700, 700)], COLOR["violet"], 12)
    arrow([(1510, 700), (1630, 700)], COLOR["violet"], 12)
    arrow([(1100, 1050), (1100, 1010)], COLOR["blue"], 12)
    arrow([(1510, 890), (1570, 890), (1570, 1130), (1630, 1130)], COLOR["violet"], 8, dashed=True)

    box((90, 1135, 610, 1315), "#FFFFFF", COLOR["line"], radius=24, width=3)
    draw.text((125, 1165), "Wearable assembly", font=section_font, fill=COLOR["ink"])
    lines_at(125, 1215, ["Headband + camera mount", "Case + cable strain relief"], small_font, COLOR["muted"], 6)

    draw.text((86, 1350), "Solid arrows = physical cables   |   Dashed arrow = optional Wi-Fi event sync   |   Person enrollment is transferred by private JSON export", font=small_font, fill=COLOR["muted"])
    image.save(path, format="PNG", optimize=True)
    return path


def make_diagram_vector() -> Path:
    """Render the connection map as a sharp vector SVG plus a high-resolution PNG."""
    svg_path = OUT / "06_hardware/wiring_diagram.svg"
    png_path = OUT / "06_hardware/wiring_diagram.png"
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" width="2400" height="1575" viewBox="0 0 1600 1050">
<defs>
 <marker id="arrow-gold" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#D89A4B"/></marker>
 <marker id="arrow-violet" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#6B4BA8"/></marker>
 <marker id="arrow-blue" markerWidth="10" markerHeight="10" refX="8" refY="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#54789B"/></marker>
 <style>text{font-family:Arial,Helvetica,sans-serif;fill:#242035}.head{font-weight:700}.muted{fill:#645E70}.small{font-size:19px}.body{font-size:23px}.section{font-size:29px;font-weight:700}.title{font-size:44px;font-weight:700}</style>
</defs>
<rect width="1600" height="1050" fill="#FBFAF8"/>
<text x="65" y="70" class="title">Raspberry Pi 3 Wearable Connection Diagram</text>
<text x="68" y="112" class="body muted">Offline recognition and spoken reminders; network sync is optional</text>

<!-- Power bank -->
<rect x="70" y="165" width="390" height="195" rx="22" fill="#F7EADB" stroke="#D89A4B" stroke-width="3"/>
<text x="100" y="210" class="section">Protected power bank</text>
<text x="100" y="253" class="body"><tspan x="100" dy="0">Regulated 5 V output</tspan><tspan x="100" dy="31">At least 2.5 A</tspan><tspan x="100" dy="31">USB-A to micro-USB cable</tspan></text>

<!-- Camera -->
<rect x="70" y="435" width="390" height="225" rx="22" fill="#EEE8F8" stroke="#6B4BA8" stroke-width="3"/>
<text x="100" y="480" class="section">CSI camera module</text>
<text x="100" y="523" class="body"><tspan x="100" dy="0">15-pin ribbon cable</tspan><tspan x="100" dy="31">Connect to CAMERA / CSI port</tspan><tspan x="100" dy="31">Power off before reseating</tspan></text>

<!-- Wearable mount -->
<rect x="70" y="755" width="390" height="175" rx="22" fill="#FFFFFF" stroke="#B9B4C0" stroke-width="3"/>
<text x="100" y="800" class="section">Wearable assembly</text>
<text x="100" y="840" class="body"><tspan x="100" dy="0">Headband + stable camera mount</tspan><tspan x="100" dy="31">Case + cable strain relief</tspan></text>

<!-- Pi -->
<rect x="590" y="205" width="520" height="650" rx="32" fill="#E6EEF4" stroke="#54789B" stroke-width="5"/>
<text x="630" y="252" class="section">Raspberry Pi 3 Model B / B+</text>
<text x="630" y="300" class="small head" style="fill:#6B4BA8">ON-DEVICE PIPELINE - OFFLINE</text>
<text x="650" y="355" class="body"><tspan x="650" dy="0">1. CSI frame from the camera</tspan><tspan x="650" dy="38">2. YuNet ONNX detects face</tspan><tspan x="650" dy="38">3. SFace ONNX creates embedding</tspan><tspan x="650" dy="38">4. Cosine matcher accepts or abstains</tspan><tspan x="650" dy="38">5. SQLite + local WAV reminder</tspan></text>
<line x1="630" y1="575" x2="1070" y2="575" stroke="#B9B4C0" stroke-width="2"/>
<text x="630" y="615" class="small head">Physical interfaces</text>
<text x="650" y="658" class="body"><tspan x="650" dy="0">micro-USB: regulated 5 V power</tspan><tspan x="650" dy="35">15-pin CSI: camera ribbon</tspan><tspan x="650" dy="35">3.5 mm A/V: powered speaker</tspan><tspan x="650" dy="35">microSD: OS, ONNX models, local data</tspan></text>

<!-- Speaker -->
<rect x="1190" y="485" width="340" height="220" rx="22" fill="#F7EADB" stroke="#D89A4B" stroke-width="3"/>
<text x="1220" y="530" class="section">Powered speaker</text>
<text x="1220" y="574" class="body"><tspan x="1220" dy="0">3.5 mm analog input</tspan><tspan x="1220" dy="31">Active / amplified</tspan><tspan x="1220" dy="31">Do not use a bare driver</tspan></text>

<!-- Website/backend -->
<rect x="1190" y="770" width="340" height="190" rx="22" fill="#F2EFF6" stroke="#6B4BA8" stroke-width="3"/>
<text x="1220" y="814" class="section">Website / backend</text>
<text x="1220" y="856" class="body"><tspan x="1220" dy="0">Optional built-in Wi-Fi</tspan><tspan x="1220" dy="31">Status / unknown / timing only</tspan><tspan x="1220" dy="31">No face photos or embeddings</tspan></text>

<!-- microSD card -->
<rect x="690" y="905" width="400" height="92" rx="18" fill="#E6EEF4" stroke="#54789B" stroke-width="3"/>
<text x="720" y="944" class="body head">microSD card inserted in Pi slot</text>
<text x="720" y="976" class="small muted">Raspberry Pi OS + local database + WAV files</text>

<!-- cable paths -->
<path d="M460 260 H515 V420 H590" fill="none" stroke="#D89A4B" stroke-width="8" marker-end="url(#arrow-gold)"/>
<path d="M460 548 H520 V548 H590" fill="none" stroke="#6B4BA8" stroke-width="8" marker-end="url(#arrow-violet)"/>
<rect x="462" y="503" width="118" height="38" rx="8" fill="#FBFAF8"/><text x="468" y="529" class="small">CSI ribbon</text>
<path d="M1110 680 H1150 V600 H1190" fill="none" stroke="#6B4BA8" stroke-width="8" marker-end="url(#arrow-violet)"/>
<path d="M850 855 V905" fill="none" stroke="#54789B" stroke-width="8" marker-end="url(#arrow-blue)"/>
<path d="M1110 810 H1150 V865 H1190" fill="none" stroke="#6B4BA8" stroke-width="6" stroke-dasharray="12 10" marker-end="url(#arrow-violet)"/>

<text x="70" y="1025" class="small muted">Solid arrows = physical cables. Dashed arrow = optional telemetry only. Enrollment JSON is transferred separately by a caregiver.</text>
</svg>'''
    svg_path.write_text(svg, encoding="utf-8")
    subprocess.run(["magick", "-background", "white", str(svg_path), "-resize", "2400x", "-alpha", "remove", str(png_path)], check=True)
    return png_path


def styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("DeliverTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=25, leading=30, textColor=colors.HexColor("#111111"), alignment=TA_LEFT, spaceAfter=14),
        "subtitle": ParagraphStyle("DeliverSubtitle", parent=base["Normal"], fontName="Helvetica", fontSize=12, leading=17, textColor=colors.HexColor("#444444"), spaceAfter=12),
        "h1": ParagraphStyle("DeliverH1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=colors.HexColor("#111111"), spaceBefore=8, spaceAfter=8, keepWithNext=True),
        "h2": ParagraphStyle("DeliverH2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=colors.HexColor("#222222"), spaceBefore=7, spaceAfter=5, keepWithNext=True),
        "body": ParagraphStyle("DeliverBody", parent=base["BodyText"], fontName="Helvetica", fontSize=9.2, leading=13.3, textColor=colors.HexColor("#222222"), spaceAfter=7),
        "small": ParagraphStyle("DeliverSmall", parent=base["BodyText"], fontName="Helvetica", fontSize=8, leading=10.5, textColor=colors.HexColor("#333333"), spaceAfter=4),
        "caption": ParagraphStyle("DeliverCaption", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=8, leading=10, textColor=colors.HexColor("#555555"), alignment=TA_CENTER, spaceAfter=8),
        "center": ParagraphStyle("DeliverCenter", parent=base["BodyText"], fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#222222"), alignment=TA_CENTER),
    }


def footer(canvas, doc):
    canvas.saveState()
    page_w, _ = letter
    canvas.setStrokeColor(colors.HexColor("#A0A0A0"))
    canvas.setLineWidth(0.5)
    canvas.line(0.62 * inch, 0.48 * inch, page_w - 0.62 * inch, 0.48 * inch)
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#555555"))
    canvas.drawString(0.65 * inch, 0.31 * inch, "Memento capstone | benchmark and hardware status as documented")
    canvas.drawRightString(page_w - 0.65 * inch, 0.31 * inch, f"Page {doc.page}")
    canvas.restoreState()


def para(text: str, style):
    return Paragraph(text, style)


def table(data, widths, header=True, font_size=8.3):
    pstyles = styles()
    converted = []
    for row_index, row in enumerate(data):
        if header and row_index == 0:
            cell_style = ParagraphStyle("DeliverTableHeader", parent=pstyles["small"], fontName="Helvetica-Bold", textColor=colors.white)
        else:
            cell_style = pstyles["small"]
        converted.append([Paragraph(str(cell), cell_style) for cell in row])
    t = Table(converted, colWidths=widths, repeatRows=1 if header else 0, hAlign="LEFT")
    commands = [
        ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#888888")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("ROWBACKGROUNDS", (0, 1 if header else 0), (-1, -1), [colors.white, colors.HexColor("#F1F1F1")]),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#353535"))]
    t.setStyle(TableStyle(commands))
    return t


def color_figure(path: Path, width: float, height: float):
    """Keep the original palette and leave the full-resolution exports untouched."""
    data = BytesIO()
    with Image.open(path) as original:
        figure = original.convert("RGB")
        figure.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
        figure.save(data, format="JPEG", quality=74, subsampling=2, optimize=True)
    data.seek(0)
    return PDFImage(data, width=width, height=height, kind="proportional")


def build_evaluation_pdf(path: Path, full: bool = False) -> None:
    s = styles()
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=0.62*inch, leftMargin=0.62*inch, topMargin=0.62*inch, bottomMargin=0.65*inch, title="Memento Capstone Evaluation Report", author="Memento Capstone")
    story = []
    story.extend([
        Spacer(1, 0.62*inch),
        para("Memento Capstone", s["title"]),
        para("Full Project and Model Evaluation Report" if full else "Model Evaluation Report", s["h1"]),
        para("Black-and-white report layout with the original Python figure colors preserved.", s["subtitle"]),
        Spacer(1, 0.18*inch),
        para("Decision: the combined YuNet + SFace pipeline clears the 80% Known Top-1 target on the fixed FEI test split. The Raspberry Pi 3 camera-to-audio response target and live-camera accuracy remain unverified.", s["body"]),
        Spacer(1, 0.12*inch),
    ])
    metrics_table = [
        ["Test metric", "Measured value", "Sample"],
        ["Known Top-1 accuracy", "98.6%", "493 / 500 known queries"],
        ["Known-query error rate", "1.4%", "7 / 500 known queries"],
        ["Macro F1", "99.22%", "101 classes including Unknown"],
        ["Unknown FPIR", "0%", "0 / 700 unknown queries"],
        ["Validation-locked threshold", "0.57770098", "Chosen on validation only"],
    ]
    story.append(table(metrics_table, [2.0*inch, 1.45*inch, 3.1*inch]))
    story.extend([Spacer(1, 14), para("The app's current runtime threshold is 0.45 and remains provisional. The FEI threshold above is benchmark-specific and must not be described as a live-camera calibration.", s["body"]), PageBreak()])

    story += [para("1. Models and evaluation scope", s["h1"]),
              para("YuNet detects one face and five alignment landmarks. SFace aligns the face and produces a normalized embedding. A cosine matcher applies a confidence threshold and minimum margin, then returns a person or abstains. These are pretrained ONNX components; the project does not train or fine-tune them.", s["body"]),
              para("The saved evaluation measures the whole detection + embedding + matching pipeline. It does not measure standalone YuNet detection accuracy or standalone SFace identity accuracy. The pipeline score must not be copied into either model's independent results column.", s["body"])]
    component_table = [
        ["Component", "Role", "Independent metric status"],
        ["YuNet detector", "Face box + landmarks", "Not individually measured"],
        ["SFace recognizer", "Aligned face embedding", "Not individually measured"],
        ["Cosine matcher + threshold", "Open-set identity decision / abstention", "No separate learned-model score"],
        ["Complete pipeline", "Detection + embedding + matching", "98.6% Known Top-1; 99.22% Macro F1; 0% FPIR"],
    ]
    story.extend([Spacer(1, 4), table(component_table, [1.55*inch, 2.35*inch, 2.65*inch]), Spacer(1, 10),
                  para("Model artifact files are .onnx. The source revision, MIT/Apache-2.0 licenses, and SHA-256 hashes are in the model folder. Pi 3 inference uses OpenCV's FaceDetectorYN and FaceRecognizerSF APIs; verify both APIs on the target OS image before the demo.", s["body"]), PageBreak()])

    story += [para("2. Dataset and test protocol", s["h1"]),
              para("FEI Face Database: 2,800 original color images from 200 identities. One hundred known identities contributed four gallery images, five validation images, and five test images each. Fifty validation-only and fifty separate test-only unknown identities contributed fourteen images apiece. The held-out test has 500 known and 700 unknown queries.", s["body"]),
              para("Split seed 20261108. Exact duplicates were grouped, and within-person near-duplicate images were kept inside a single split. The dataset source does not document session IDs or camera/lens metadata. This is an image-level benchmark without session grouping.", s["body"]),
              para("FEI permits research use but prohibits redistribution or reproduction of the database. The 2,800 images, source archives, and detailed manifest stay local and are not included in the public repository or source archive.", s["body"]),
              para("Threshold selection", s["h2"]),
              para("The cosine threshold 0.577700983985554 was selected on validation with a maximum 5% unknown-FPIR constraint and locked before test. Validation Known Top-1 was 98.4%, Macro F1 99.02%, and unknown FPIR was 1/700 (0.14%). The separate test split was then scored once with the locked setting.", s["body"]), PageBreak()]

    story += [para("3. Error analysis and requirement status", s["h1"]),
              para("Seven of 500 known test queries were incorrect or rejected (1.4% known-query error). This includes seven known-face detection/encoding failures. Six of 400 gallery images failed detection or encoding. Nine unknown queries failed detection/encoding; all unknown queries were rejected as unknown at the locked benchmark threshold.", s["body"])]
    requirement_table = [
        ["Capstone requirement", "Current evidence", "Status"],
        ["Accuracy >= 80%", "Known Top-1 98.6% on FEI test", "Met on this fixed-image split only"],
        ["Response <= 2 seconds", "Laptop x86-64 processing p95 51.7 ms", "Pi 3 camera-to-audio not measured"],
        ["Offline operation", "Local ONNX + SQLite + WAV path implemented", "Needs physical Pi 3 offline demo"],
        ["Confidence reliability", "Validation threshold locked for FEI benchmark", "Website default 0.45 remains provisional"],
    ]
    story.extend([table(requirement_table, [1.35*inch, 2.85*inch, 2.35*inch]), Spacer(1, 10),
                  para("The 51.7 ms p95 is local x86-64 image processing. It excludes camera capture and sound playback. The Pi runtime's current response_ms starts after frame capture and ends after matching, before aplay launches; it does not measure acoustic onset. These values cannot establish the two-second capstone requirement.", s["body"]), PageBreak()])

    fig_names = [
        "01_test_metrics.png", "02_dataset_split.png", "03_test_outcomes.png", "04_similarity_distribution.png",
        "05_margin_distribution.png", "06_detection_encoding_failures.png", "07_identity_recall.png",
        "08_validation_operating_curve.png", "09_cpu_latency.png", "10_decision_flow.png",
        "confusion_matrix.png", "accuracy_fpir_threshold.png",
    ]
    captions = [
        "Known Top-1, Macro F1, and unknown false identification on the held-out test set.",
        "FEI image allocation across gallery, validation, and test identities.",
        "Counts of test outcomes for known and unknown queries.",
        "Best similarity score distribution by query group; threshold locked on validation.",
        "Difference between the best and second-best match scores.",
        "Face detection or embedding extraction failure rate by image group.",
        "Distribution of correctly identified test images per enrolled person.",
        "Validation accuracy versus unknown false positive identification rate.",
        "Local x86-64 CPU image processing latency; not camera-to-audio or Pi latency.",
        "Decision stages from input image to match or safe abstention.",
        "Anonymized test confusion matrix; no identity names are disclosed.",
        "Validation threshold curve used to select and lock the operating point.",
    ]
    for index, (name, caption) in enumerate(zip(fig_names, captions), start=1):
        image_path = OUT / "01_results/figures_color" / name
        story.extend([para(f"4.{index} Figure {index:02d}", s["h1"]),
                      para(caption, s["body"]),
                      color_figure(image_path, 6.55*inch, 4.8*inch),
                      PageBreak()])

    story += [para("5. Web and Pi data flow", s["h1"]),
              para("The Next.js web app and API use MongoDB Atlas for private accounts and caregiver-entered memories. The private FastAPI service handles website face processing. For Pi use, a caregiver exports one person's embedding JSON and transfers it by a trusted local method. Pi recognition then runs fully on device using ONNX models and SQLite. Optional Wi-Fi sync sends device status, unknown-result status, and timing only; it does not send face images, names, or embeddings.", s["body"]),
              para(f"Public GitHub repository: <link href='{REPO_URL}' color='black'>{REPO_URL}</link><br/>Vercel deployment URL: <link href='{DEPLOY_URL}' color='black'>{DEPLOY_URL}</link>", s["body"]),
              para("A prior browser sign-in attempt displayed HTTP 500. Recheck the production runtime and Atlas connectivity before sharing the site as a working demo.", s["body"])]

    if full:
        story.extend([PageBreak(), para("6. Raspberry Pi 3 hardware", s["h1"]),
                      para("Target: Raspberry Pi 3 Model B or B+. Core connections are CSI camera ribbon, active speaker at the 3.5 mm A/V jack, microSD storage, and stable 5 V / 2.5 A micro-USB power. Pi 3 built-in Wi-Fi is optional. The figure uses colored connector paths for readability; the report body and tables remain black and white.", s["body"]),
                      color_figure(OUT / "06_hardware/wiring_diagram.png", 6.65*inch, 4.25*inch),
                      para("Figure 13. Physical connectors and optional telemetry link. No GPIO wiring is needed for the current runtime.", s["caption"]),
                      para("Bill of materials", s["h2"]),
                      table([
                          ["Item", "Qty", "Connection / notes"],
                          ["Raspberry Pi 3 Model B/B+", "1", "Confirm exact board revision"],
                          ["CSI camera + 15-pin ribbon", "1", "CAMERA connector; power off before reseating"],
                          ["microSD 16 GB+", "1", "OS, ONNX weights, SQLite, WAV"],
                          ["5 V / 2.5 A micro-USB supply", "1", "Bench supply; regulated and stable"],
                          ["Protected 5 V power bank >=2.5 A", "1", "Wearable supply; not a bare cell"],
                          ["Active 3.5 mm speaker", "1", "Built-in amplifier; own power"],
                          ["Case, headband mount, cable relief", "1 set", "Keep ribbon strain-free and camera stable"],
                      ], [2.1*inch, 0.55*inch, 3.9*inch]),
                      para("Validate at least 30 camera-to-audio trials on the exact Pi 3. The current response_ms log starts after capture and ends after matching, before aplay launches; it does not measure capture time or acoustic onset. Add a capture-start marker and a first-audio-onset timestamp. The capstone criterion is maximum <= 2 seconds. Also test no-face, unknown-face, and offline operation.", s["body"]),
                      para("References: <link href='https://www.raspberrypi.com/documentation/computers/getting-started.html' color='black'>Raspberry Pi power recommendations</link>; <link href='https://www.raspberrypi.com/documentation/accessories/camera-software.html' color='black'>camera and Picamera2</link>; <link href='https://www.raspberrypi.com/documentation/computers/raspberry-pi.html' color='black'>board hardware</link>.", s["small"])])

    story.extend([PageBreak(), para("References and artifact provenance", s["h1"]),
                  para("FEI Face Database: <link href='https://fei.edu.br/~cet/facedatabase.html' color='black'>official data source and use terms</link>.", s["body"]),
                  para("YuNet detector: <link href='https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet' color='black'>OpenCV Zoo model and license</link>. SFace recognizer: <link href='https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface' color='black'>OpenCV Zoo model and license</link>. File revisions and SHA-256 values are listed in the local model metadata.", s["body"]),
                  para("Raspberry Pi 3 power recommendation: <link href='https://www.raspberrypi.com/documentation/computers/getting-started.html' color='black'>Getting started / power supplies</link>. CSI camera software: <link href='https://www.raspberrypi.com/documentation/accessories/camera-software.html' color='black'>Camera software and Picamera2</link>. Board ports: <link href='https://www.raspberrypi.com/documentation/computers/raspberry-pi.html' color='black'>Raspberry Pi computer hardware</link>.", s["body"]),
                  para("The project measures end-to-end open-set identification with the complete YuNet + SFace + matcher pipeline. Standalone model metrics are not reported because this evaluation did not isolate them.", s["body"])])

    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def build_hardware_pdf(path: Path) -> None:
    s = styles()
    doc = SimpleDocTemplate(str(path), pagesize=letter, rightMargin=0.62*inch, leftMargin=0.62*inch, topMargin=0.62*inch, bottomMargin=0.65*inch, title="Raspberry Pi 3 Hardware Report", author="Memento Capstone")
    story = [
        para("Raspberry Pi 3 Hardware", s["title"]),
        para("Wiring, parts, and assembly report", s["h1"]),
        para("Black-and-white report pages with a color connector diagram for clarity.", s["subtitle"]),
        para("Target: Raspberry Pi 3 Model B/B+ running local YuNet + SFace recognition, SQLite templates, and caregiver-approved WAV reminders. Physical-device performance remains unmeasured.", s["body"]),
        para("Connection diagram", s["h1"]),
        PDFImage(str(OUT / "06_hardware/wiring_diagram.png"), width=6.75*inch, height=4.35*inch, kind="proportional"),
        para("Solid arrows are physical cables. Dashed line is optional telemetry sync. Enrollment JSON is transferred separately by a caregiver.", s["caption"]),
        PageBreak(),
        para("Bill of materials", s["h1"]),
    ]
    with (OUT / "06_hardware/BOM.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    bom_table = [["Component", "Qty", "Role / connection"]]
    bom_table.extend([[row["item"], row["quantity"], row["purpose"] + ". " + row["connection_or_notes"]] for row in rows])
    story += [table(bom_table, [2.0*inch, 0.5*inch, 4.0*inch]), PageBreak(),
              para("Assembly sequence", s["h1"]),
              para("1. Image the microSD card with Raspberry Pi OS Lite 32-bit. 2. With power disconnected, attach the CSI ribbon and check its orientation and latch. 3. Place the board in a vented case and mount the camera securely at eye level. 4. Connect an active speaker to the 3.5 mm A/V jack. 5. Power the Pi from a stable 5 V / 2.5 A micro-USB supply; use a protected regulated 5 V power bank for wearable trials. 6. Check camera enumeration, verify OpenCV's FaceDetectorYN and FaceRecognizerSF APIs, download and hash-check the ONNX files, import consented enrollment data, and test a still image before enabling continuous capture.", s["body"]),
              para("Signal flow and offline operation", s["h1"]),
              para("Camera frame -> YuNet detection -> SFace embedding -> local cosine matcher -> recognized person or abstention -> local SQLite and WAV playback. This loop does not require Wi-Fi or a cloud service. When connected, Wi-Fi may sync device status, unknown outcomes, and response time; face photos, embeddings, and names stay on device.", s["body"]),
              para("Acceptance test", s["h1"]),
              para("Run at least 30 trials with the final board, camera, power bank, speaker, distance, lighting, and gallery. Current response_ms starts after frame capture and ends after matching, before aplay launches; it does not measure capture time or acoustic onset. Add a capture-start marker and a first-audio-onset timestamp. Record p95 and maximum; maximum must be <=2 seconds to claim the capstone latency target. Repeat with Wi-Fi disabled and include known, unknown, no-face, and multiple-face cases. The x86-64 CPU benchmark does not replace this Pi test.", s["body"]),
              para("Official references: <link href='https://www.raspberrypi.com/documentation/computers/getting-started.html' color='black'>recommended Pi 3 supply</link>; <link href='https://www.raspberrypi.com/documentation/accessories/camera-software.html' color='black'>Picamera2 and camera setup</link>; <link href='https://www.raspberrypi.com/documentation/computers/raspberry-pi.html' color='black'>board ports</link>.", s["small"])]
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def main() -> int:
    ensure_dirs()
    copy_results_and_models()
    zip_website_source()
    diagram = make_diagram_vector()
    build_evaluation_pdf(OUT / "04_reports/model_evaluation_report_bw.pdf", full=False)
    build_evaluation_pdf(OUT / "04_reports/full_project_report_bw.pdf", full=True)
    build_hardware_pdf(OUT / "06_hardware/hardware_assembly_report_bw.pdf")
    zip_public_package()
    print(f"Built delivery package at {OUT}")
    for path in sorted(OUT.rglob("*")):
        if path.is_file() and not path.is_symlink():
            print(f"{path.relative_to(OUT)}\t{path.stat().st_size}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
