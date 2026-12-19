"""
app.py  —  NeuroClarity backend
GET  /api/health
POST /api/session/reset   { initial_context? }
POST /api/topic-shift     { utterance }
POST /api/transcribe      multipart: audio file
POST /api/session/save    { utterances, duration_seconds, metrics }
GET  /api/sessions
GET  /api/sessions/latest
"""

import re
import logging
import tempfile
import os
import json
import datetime

import numpy as np
from flask import Flask, request, jsonify
from flask_cors import CORS


from topic_detector import TopicSession
from transcription import decode
from streaming import Speech, load_voice
from review import History, restore_score, revise
from threading import Lock
from collections import OrderedDict
from flask import g, abort
from speech_metrics  import MetricsSession

from flask import send_from_directory
from pathlib import Path
DIST = Path(__file__).resolve().parent.parent / "dist"
app = Flask(__name__, static_folder=None)

@app.get("/")
@app.get("/<path:name>")
def frontend(name="index.html"):
    if name.startswith("api/"):
        abort(404)
    return send_from_directory(DIST, name if "." in name else "index.html")

CORS(app, resources={r"/api/*": {"origins": ["http://localhost:5173", "http://127.0.0.1:5173"]}})

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

WHISPER_NAME = os.environ.get("NEUROCLARITY_WHISPER_MODEL","small").strip() or "small"
_whisper_model = None
_model_lock = Lock()
_sessions = OrderedDict()
_guard = Lock()
_files = Lock()

@app.before_request
def select_live_session():
    if request.method != "POST" or request.path not in {
        "/api/session/reset", "/api/topic-shift", "/api/transcribe", "/api/correct", "/api/stream"
    }:
        return
    key = request.headers.get("X-Conversation-ID", "local")
    if not key or len(key) > 100:
        abort(400)
    with _guard:
        if key not in _sessions:
            _sessions[key] = History(TopicSession(), MetricsSession())
            if len(_sessions) > 64:
                _sessions.popitem(last=False)
        _sessions.move_to_end(key)
        g.history = _sessions[key]
        g.topic = g.history.topic
        g.key = key

SESSIONS_FILE = os.path.join(os.path.dirname(__file__), "sessions.json")


# ── Lazy model loaders ────────────────────────────────────────────────────────

def get_whisper():
    global _whisper_model

    with _model_lock:
        if _whisper_model is None:
            from faster_whisper import WhisperModel
            logger.info("Loading Faster-Whisper %s on CPU...", WHISPER_NAME)
            _whisper_model = WhisperModel(WHISPER_NAME, device="cpu", compute_type="int8")
            logger.info("Faster-Whisper %s ready.", WHISPER_NAME)
    return _whisper_model


# ── Session file helpers ───────────────────────────────────────────────────────

def load_sessions():
    if not os.path.exists(SESSIONS_FILE):
        return []
    with open(SESSIONS_FILE, encoding="utf-8") as f:
        sessions=json.load(f)
    for entry in sessions:
        restore_score(entry.get('metrics'))
    return sessions


def save_sessions(sessions):
    with open(SESSIONS_FILE+'.tmp', 'w', encoding='utf-8') as f:
        json.dump(sessions,f,indent=2,ensure_ascii=False)
    os.replace(SESSIONS_FILE+'.tmp',SESSIONS_FILE)


@app.post('/api/sessions/<int:sid>/correct')
def edit_saved(sid):
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or type(body.get('index')) is not int or not isinstance(body.get('text'),str) or not body['text'].strip():
        return jsonify(error='Check the selected line and wording.'),400
    with _files:
        sessions=load_sessions()
        entry=next((x for x in sessions if x['id']==sid),None)
        if entry is None or not 0<=body['index']<len(entry['utterances']):
            return jsonify(error='Session or line not found.'),404
        revise(entry,body['index'],body['text'].strip(),body.get('ignore') is True)
        save_sessions(sessions)
        return jsonify(entry)


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({"status": "ok", "model": "all-MiniLM-L6-v2 + Vosk live"}), 200


@app.route("/api/session/reset", methods=["POST"])
def reset_session():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("initial_context", ""), str):
        return jsonify(error="Expected a JSON object with optional text initial_context"), 400
    ctx = body.get("initial_context", "").strip()
    topic = TopicSession(
                         enabled=body.get("enabled", True) is not False)
    if ctx and topic.enabled and topic.analyze(ctx)["topic_status"] != "initializing":
        return jsonify(error="Enter a descriptive topic with at least two words."), 400
    with _guard:
        _sessions[g.key] = History(topic, MetricsSession())
    return jsonify(status="reset", seeded_with=ctx if topic.enabled else "")


def analyze_turns(text, threshold=None, audio=None):
    with g.topic.lock:
        entries = g.history.append(text, audio, threshold)
        summary = g.history.snapshot()
    last = entries[-1] if entries else dict(topic_status="skipped", topic_shift=False, similarity_score=None)
    return jsonify({**last, "text":text, "entries":entries, "metrics":{"session":summary}})


@app.post("/api/stream")
def stream_pcm():
    run = request.args.get("run","")
    seq = request.args.get("seq",type=int)
    done = request.args.get("end")=="1"
    pcm = request.get_data()
    if not run or len(run)>80 or seq is None or len(pcm)%2 or len(pcm)>64000:
        return jsonify(error="Invalid audio packet."),400
    with g.topic.lock:
        speech = getattr(g.history,"speech",None)
        if seq==0 and speech is None:
            speech = g.history.speech = Speech(run)
        if speech is None or speech.run!=run or speech.seq!=seq:
            return jsonify(error="Audio stream interrupted. Start a new conversation."),409
        reply = speech.update(g.history,pcm,done)
        if done:
            g.history.speech = None
        return jsonify(reply)


@app.post("/api/correct")
def correct():
    body = request.get_json(silent=True)
    if not isinstance(body,dict) or type(body.get("row_id")) is not int or not isinstance(body.get("text"),str) or not body["text"].strip():
        return jsonify(error="Choose a transcript row and enter its corrected wording."),400
    with g.topic.lock:
        try:
            entries=g.history.correct(body["row_id"],body["text"].strip(),body.get("ignore") is True)
        except KeyError:
            return jsonify(error="Transcript no longer available. Start a new session."),404
        return jsonify(entries=entries,replace=True,metrics={"session":g.history.snapshot()})


@app.route("/api/topic-shift", methods=["POST"])
def topic_shift():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or not isinstance(body.get("utterance"), str):
        return jsonify(error="Expected a text utterance"), 400
    utterance = body["utterance"]
    threshold = body.get("threshold")
    if threshold is not None and (type(threshold) not in (int, float) or not 0 <= threshold <= 1):
        return jsonify(error="Threshold must be a number from 0 to 1"), 400
    try:
        return analyze_turns(utterance, threshold)
    except Exception as exc:
        logger.exception("Topic analysis error: %s", exc)
        return jsonify({"error": "Internal error."}), 500



@app.route("/api/transcribe", methods=["POST"])
def transcribe():
    """
    Accepts multipart/form-data with 'audio' (webm).
    Returns transcript + all 5 real communication metrics.
    """
    if "audio" not in request.files:
        return jsonify({"error": "No audio file."}), 400

    audio_file = request.files["audio"]

    with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as tmp:
        audio_file.save(tmp)
        webm_path = tmp.name

    wav_path = webm_path.replace(".webm", ".wav")

    try:
        import imageio_ffmpeg
        import subprocess
        import soundfile as sf

        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()

        # ── webm → 16kHz mono wav ─────────────────────────────────────────────
        proc = subprocess.run(
            [ffmpeg_exe, "-y", "-i", webm_path,
             "-ar", "16000", "-ac", "1", "-f", "wav", wav_path],
            capture_output=True, timeout=30
        )
        if proc.returncode != 0:
            err = proc.stderr.decode(errors="replace")[-300:]
            return jsonify({"error": f"Audio conversion failed: {err}"}), 500

        # ── Load wav ──────────────────────────────────────────────────────────
        audio_np, sr = sf.read(wav_path, dtype="float32")
        if audio_np.ndim > 1:
            audio_np = audio_np.mean(axis=1)
        duration_sec = len(audio_np) / sr

        retry = request.form.get("retry")
        text,whisper_words,mode=decode(get_whisper(), audio_np, manual=retry is not None)
    except Exception as exc:
        logger.exception("Transcription error: %s", exc)
        return jsonify({"error": str(exc)}), 500
    finally:
        for p in [webm_path, wav_path]:
            try: os.unlink(p)
            except Exception: pass

    audio=(whisper_words,duration_sec,request.form.get("run","default"))
    with g.topic.lock:
        if retry is not None:
            if not retry.isdigit() or int(retry)>=len(g.history.events):
                return jsonify(error="Recording unavailable. Start a new session."),404
            index=int(retry)
            if not text:
                return jsonify(error="No clear speech found. Original transcript kept."),422
            try:
                entries=g.history.replace_clip(index,text,audio)
            except ValueError as exc:
                return jsonify(error=str(exc)),409
        else:
            index=len(g.history.events)
            entries=g.history.append(text,audio,None)
        summary=g.history.snapshot()
    last=entries[-1] if entries else dict(topic_status="skipped",topic_shift=False,similarity_score=None)
    return jsonify({**last,"text":text,"entries":entries,"replace":retry is not None,
                    "clip":index,"decode_mode":mode,"metrics":{"session":summary}})


@app.route("/api/session/save", methods=["POST"])
def save_session():
    body = request.get_json(silent=True)
    if not body:
        return jsonify({"error": "JSON body required."}), 400
    with _files:
        sessions = load_sessions()
        entry = {
            "id":         max((x["id"] for x in sessions),default=0)+1,
            "initial_context":body.get("initial_context",""),
            "timestamp":  datetime.datetime.now().isoformat(timespec="seconds"),
            "duration":   body.get("duration_seconds", 0),
            "utterances": body.get("utterances", []),
            "metrics":    body.get("metrics", {}),
        }
        sessions.append(entry)
        save_sessions(sessions)
    logger.info("Session %d saved (%d utterances)", entry["id"], len(entry["utterances"]))
    return jsonify({"status": "saved", "session_id": entry["id"]}), 200


@app.route("/api/sessions", methods=["GET"])
def get_sessions():
    return jsonify(load_sessions()), 200


@app.route("/api/sessions/latest", methods=["GET"])
def get_latest_session():
    sessions = load_sessions()
    if not sessions:
        return jsonify({"error": "No sessions saved yet."}), 404
    return jsonify(sessions[-1]), 200


@app.route("/api/debug/save-audio", methods=["POST"])
def debug_save_audio():
    """
    Save the incoming audio as a wav file to debug/last_chunk.wav
    so you can play it back and verify what Whisper is hearing.
    """
    if "audio" not in request.files:
        return jsonify({"error": "No audio."}), 400
    audio_file = request.files["audio"]
    debug_dir = os.path.join(os.path.dirname(__file__), "debug")
    os.makedirs(debug_dir, exist_ok=True)
    webm_path = os.path.join(debug_dir, "last_chunk.webm")
    wav_path  = os.path.join(debug_dir, "last_chunk.wav")
    audio_file.save(webm_path)
    try:
        import imageio_ffmpeg, subprocess
        ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
        subprocess.run([ffmpeg_exe, "-y", "-i", webm_path,
                        "-ar", "16000", "-ac", "1", wav_path],
                       capture_output=True, timeout=15)
        import soundfile as sf
        import numpy as np
        audio_np, sr = sf.read(wav_path, dtype="float32")
        rms  = float(np.sqrt(np.mean(audio_np ** 2)))
        peak = float(np.max(np.abs(audio_np)))
        return jsonify({
            "saved_to": wav_path,
            "duration_sec": round(len(audio_np) / sr, 2),
            "rms": round(rms, 6),
            "peak": round(peak, 6),
            "message": "Play debug/last_chunk.wav to hear what Whisper receives",
        }), 200
    except Exception as exc:
        return jsonify({"error": str(exc)}), 500


if __name__ == "__main__":
    print("Preparing live speech and topic detection...",flush=True)
    load_voice()
    from topic_detector import embed
    embed("Prepare live topic detection")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    import webbrowser
    from werkzeug.serving import make_server
    from threading import Timer
    if not (DIST / "index.html").is_file():
        raise SystemExit("Missing dist/index.html. Extract the entire ZIP first.")
    with make_server("127.0.0.1", 0, app, threaded=True) as server:
        url = f"http://127.0.0.1:{server.server_port}/conversation"
        print(f"NeuroClarity is running. Open {url} and keep this window open.", flush=True)
        if not os.getenv("NO_BROWSER"):
            Timer(0.6, webbrowser.open, args=(url,)).start()
        server.serve_forever()
