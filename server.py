"""Server audio untuk Suara Studio.

Menerima teks dari index.html, lalu menghasilkan MP3 memakai edge-tts.
Teks panjang dipecah per kalimat supaya tidak ada batas jumlah karakter.

Jalankan:
    pip install -r requirements.txt
    python server.py
Lalu buka http://localhost:5000
"""
import asyncio
import re

import edge_tts
from flask import Flask, Response, jsonify, request, send_from_directory

app = Flask(__name__, static_folder=None)

VOICE_RE = re.compile(r"^[a-z]{2,3}-[A-Z]{2}-[A-Za-z]+Neural$")
RATE_RE = re.compile(r"^[+-]\d{1,3}%$")
PITCH_RE = re.compile(r"^[+-]\d{1,3}Hz$")

# Suara cadangan bila suara yang dipilih sedang tidak tersedia.
FALLBACK = {
    "id": {"m": "id-ID-ArdiNeural", "f": "id-ID-GadisNeural"},
    "en": {"m": "en-US-GuyNeural", "f": "en-US-JennyNeural"},
}

CHUNK_LIMIT = 2500  # karakter per potongan


def split_text(text, limit=CHUNK_LIMIT):
    """Pecah teks per paragraf lalu per kalimat, tiap potongan <= limit."""
    parts = []
    for para in re.split(r"\n+", text):
        para = para.strip()
        if not para:
            continue
        buf = ""
        for sentence in re.split(r"(?<=[.!?…])\s+", para):
            while len(sentence) > limit:
                if buf:
                    parts.append(buf)
                    buf = ""
                parts.append(sentence[:limit])
                sentence = sentence[limit:]
            if not sentence:
                continue
            if buf and len(buf) + len(sentence) + 1 > limit:
                parts.append(buf)
                buf = sentence
            else:
                buf = (buf + " " + sentence).strip()
        if buf:
            parts.append(buf)
    return parts


async def synthesize(text, voice, rate, pitch, volume):
    audio = bytearray()
    for chunk in split_text(text):
        communicate = edge_tts.Communicate(chunk, voice, rate=rate, pitch=pitch, volume=volume)
        async for message in communicate.stream():
            if message["type"] == "audio":
                audio += message["data"]
    return bytes(audio)


@app.after_request
def add_cors(resp):
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    return resp


@app.get("/")
def index():
    return send_from_directory(".", "index.html")


@app.get("/api/health")
def health():
    return jsonify(ok=True)


@app.route("/api/tts", methods=["POST", "OPTIONS"])
def tts():
    if request.method == "OPTIONS":
        return ("", 204)

    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    voice = data.get("voice") or ""
    gender = data.get("gender") if data.get("gender") in ("m", "f") else "f"
    rate = data.get("rate") or "+0%"
    pitch = data.get("pitch") or "+0Hz"
    volume = data.get("volume") or "+0%"

    if not text:
        return Response("Teks kosong.", status=400)
    if not VOICE_RE.match(voice):
        return Response("Nama suara tidak valid.", status=400)
    if not (RATE_RE.match(rate) and RATE_RE.match(volume) and PITCH_RE.match(pitch)):
        return Response("Format kecepatan, nada, atau volume tidak valid.", status=400)

    try:
        audio = asyncio.run(synthesize(text, voice, rate, pitch, volume))
    except Exception:
        # Coba lagi dengan suara cadangan untuk bahasa yang sama.
        fallback = FALLBACK.get(voice[:2], FALLBACK["en"])[gender]
        try:
            audio = asyncio.run(synthesize(text, fallback, rate, pitch, volume))
        except Exception as exc:
            return Response(
                "Gagal menghubungi layanan suara. Pastikan komputer terhubung ke internet. (%s)" % exc,
                status=502,
            )

    if not audio:
        return Response("Layanan suara tidak mengembalikan audio.", status=502)
    return Response(audio, mimetype="audio/mpeg")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, threaded=True)
