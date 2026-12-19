import type { Metadata } from "next";
import Image from "next/image";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Memora | Project Overview",
  description: "Hardware, wiring, and the YuNet plus SFace face-recognition workflow behind Memora.",
};

const hardware = [
  {
    src: "/hardware/raspberry-pi-3b-plus.jpg",
    alt: "The Raspberry Pi 3 Model B Plus board used in the prototype",
    title: "Raspberry Pi 3 B+",
    detail: "Runs the camera client and communicates with the Memora website over Wi-Fi.",
  },
  {
    src: "/hardware/ov5647-camera-ribbon.jpg",
    alt: "The OV5647 camera board with its CSI ribbon cable",
    title: "OV5647 camera and CSI ribbon",
    detail: "The camera attaches to the Pi’s 15-pin CSI connector. Camera detection still needs verification on the final board.",
  },
  {
    src: "/hardware/wired-earphones.jpg",
    alt: "Wired earphones used for the Raspberry Pi audio output test",
    title: "Wired earphones",
    detail: "The 3.5 mm Pi jack plays spoken reminders and test audio. The jack is output only.",
  },
  {
    src: "/hardware/microsd-card.jpg",
    alt: "The 16 GB microSD card used with the Raspberry Pi",
    title: "16 GB microSD card",
    detail: "Stores Raspberry Pi OS and the local device software.",
  },
  {
    src: "/hardware/power-bank.jpg",
    alt: "The 10,000 mAh power bank shown in the bench prototype photo",
    title: "Portable power for the bench prototype",
    detail: "The Pi 3 B+ requires a stable 5 V supply rated for 2.5 A. The pictured setup reported undervoltage during one boot, so the supply and cable still need validation.",
  },
];

const yunetPseudocode = `INPUT: color frame (BGR)
height, width = frame.shape
detector.setInputSize(width, height)
faces = detector.detect(frame)

IF no faces: return NO_FACE
IF more than one face: return MULTIPLE_FACES

RETURN the single face box and five landmarks`;

const sfacePseudocode = `INPUT: frame, one face with landmarks, enrolled gallery
aligned = recognizer.alignCrop(frame, face)
embedding = recognizer.feature(aligned)
embedding = embedding / norm(embedding)

FOR each person in gallery:
    score[person] = best cosine similarity to their templates

best, second = highest two person scores
IF best < configured threshold: return UNKNOWN
IF best - second < minimum margin: return AMBIGUOUS
RETURN KNOWN(best person)`;

export default function ProjectPage() {
  return (
    <main className="project-page">
      <header className="project-nav">
        <Link className="project-brand" href="/" aria-label="Memora home">
          <span className="project-brand-icon" aria-hidden="true">M</span>
          <span>Memora</span>
        </Link>
        <Link className="button primary project-app-link" href="/">Open the Memora app</Link>
      </header>

      <section className="project-hero">
        <div className="project-hero-copy">
          <span className="eyebrow">PERSONAL MEMORY ASSISTANT</span>
          <h1>Familiar faces.<br /><em>Closer to home.</em></h1>
          <p>Memora helps a person recall familiar people using caregiver-enrolled face templates and relationship details entered by the caregiver.</p>
          <div className="project-tags"><span>Raspberry Pi 3 B+</span><span>YuNet + SFace</span><span>Next.js website</span></div>
          <Link className="button primary" href="/">Open the private workspace</Link>
        </div>
        <figure className="project-hero-photo">
          <Image src="/hardware/prototype-assembly.jpg" alt="The project’s Raspberry Pi, camera ribbon, wired earphones, and portable power shown together on the bench" width={1400} height={1400} priority sizes="(max-width: 800px) 100vw, 50vw" />
          <figcaption>Actual bench prototype assembled from the project hardware.</figcaption>
        </figure>
      </section>

      <section className="project-section" id="hardware">
        <div className="project-section-heading">
          <span className="eyebrow">THE PHYSICAL BUILD</span>
          <h2>Hardware used in the prototype</h2>
          <p>These photos show the components supplied for the build. The wiring diagram records how the camera, storage, audio, power, and setup connection fit together.</p>
        </div>
        <div className="hardware-grid">
          {hardware.map((part) => (
            <figure className="hardware-card" key={part.title}>
              <Image src={part.src} alt={part.alt} width={1400} height={1400} sizes="(max-width: 650px) 100vw, (max-width: 1000px) 50vw, 33vw" />
              <figcaption><strong>{part.title}</strong><span>{part.detail}</span></figcaption>
            </figure>
          ))}
        </div>
        <figure className="wiring-card">
          <div><span className="eyebrow">CONNECTION PLAN</span><h3>From camera input to spoken reminder</h3><p>CSI carries the camera image. The analog jack sends sound to the earphones. Wi-Fi supports the website connection; the laptop Ethernet link is used for setup and SSH diagnostics. Conversation recording uses the microphone on the browser device; the Pi’s 3.5 mm jack is output only.</p></div>
          <Image src="/hardware/wiring-diagram.png" alt="Wiring diagram connecting the OV5647 camera, 5 V supply, microSD, wired earphones, Ethernet setup laptop, and Wi-Fi to the Raspberry Pi 3 B Plus" width={1720} height={1040} sizes="(max-width: 800px) 100vw, 70vw" />
        </figure>
      </section>

      <section className="project-section model-section" id="models">
        <div className="project-section-heading">
          <span className="eyebrow">FACE-RECOGNITION PIPELINE</span>
          <h2>Two models, two distinct jobs</h2>
          <p>The pseudocode follows the project implementation. YuNet detects and locates a face; SFace turns the aligned crop into a vector for gallery matching.</p>
        </div>
        <div className="model-grid">
          <article className="model-card">
            <div className="model-card-top"><span className="model-index">01</span><span className="model-chip">DETECTOR</span></div>
            <h3>YuNet · face detection</h3>
            <p>Finds face boundaries and five landmarks. The pipeline accepts a frame only when exactly one face is detected.</p>
            <pre><code>{yunetPseudocode}</code></pre>
            <a className="project-source-link" href="https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet" target="_blank" rel="noreferrer">OpenCV Zoo YuNet source</a>
          </article>
          <article className="model-card">
            <div className="model-card-top"><span className="model-index">02</span><span className="model-chip">RECOGNIZER</span></div>
            <h3>SFace · face embedding and match</h3>
            <p>Aligns the face, creates a normalized embedding, and compares it with the enrolled templates.</p>
            <pre><code>{sfacePseudocode}</code></pre>
            <a className="project-source-link" href="https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface" target="_blank" rel="noreferrer">OpenCV Zoo SFace source</a>
          </article>
        </div>
        <aside className="model-note"><strong>How to interpret a match</strong><p>The configured similarity threshold and margin decide whether the result is known, unknown, or ambiguous. These pretrained models are not retrained on the user’s photos. The relationship is entered by the caregiver; the face model does not infer it. The current website threshold is provisional for live-camera use.</p></aside>
      </section>

      <section className="project-qr-section" id="qr">
        <div className="project-qr-copy"><span className="eyebrow">SHARE THE PROJECT</span><h2>Scan to open Memora</h2><p>This QR code opens the public hardware and model overview. Use the app link at the top of the page to reach sign-in.</p><a className="button secondary" href="/memora-qr.png" download="Memora-Website-QR.png">Download the QR code</a></div>
        <a className="qr-image-link" href="/memora-qr.png" download="Memora-Website-QR.png" aria-label="Download QR code linking to the Memora project overview"><Image src="/memora-qr.png" alt="QR code linking to the Memora project overview" width={1000} height={1000} /></a>
      </section>

      <footer className="project-footer"><span>Memora · Capstone prototype</span><span>Face matches are suggestions. Confirm identity before recording a conversation.</span></footer>
    </main>
  );
}
