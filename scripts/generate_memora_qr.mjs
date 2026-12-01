import QRCode from "qrcode";
import { mkdir } from "node:fs/promises";

const projectUrl = "https://dementia-face-memory-capstone.vercel.app/project";
const outputPaths = [
  "public/memora-qr.png",
  "deliverables/05_website/Memora-Website-QR.png",
];

for (const outputPath of outputPaths) {
  await mkdir(outputPath.slice(0, outputPath.lastIndexOf("/")), { recursive: true });
  await QRCode.toFile(outputPath, projectUrl, {
    type: "png",
    errorCorrectionLevel: "H",
    margin: 4,
    width: 1000,
    color: { dark: "#211733", light: "#ffffff" },
  });
}

console.log(`Generated Memora QR code for ${projectUrl}`);
