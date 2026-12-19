# NeuroClarity | Live English transcription

Extract the entire archive. Open Anaconda PowerShell in the folder containing backend, src and dist. If the environment was deleted, create it with `conda create -n neuroclarity python=3.11 -y`.

```powershell
conda activate neuroclarity
python -m pip install -r backend/requirements-audio.txt
python -u backend/app.py
```

Keep the terminal open. On the first launch allow internet access for the Vosk English model and MiniLM. Wait for the browser to open or use the address printed by Python. The frontend is built. No npm command or update patch is required.

Choose Start Talking with Topic Shift Detection enabled. Allow microphone access in Chrome or Edge. Tap the microphone and speak English. Partial words can change while you speak. Green means the current topic continues. Red indicates a possible change. Continuing the new topic should return to green. The transcript and metrics update automatically when phrases finish. Stop saves the session. Edit and Ignore are optional in the summary.

Live recognition uses local Vosk. The optional Faster-Whisper utilities are separate. Models and Python packages are downloaded separately. The experimental practice score needs at least ten seconds of timed speech, ten spoken words and enough meaningful turns for two topic and coherence comparisons. Speed, pauses and filler counts depend on recognition quality.

Saved history is local to backend/sessions.json. A fresh installation starts empty. If you still have a previous copy, close both servers and copy the old sessions.json before the first run, without overwriting any existing data.

To check the Python code from the backend folder run `python -m unittest test_audio test_review test_enhanced -q`. To rebuild after changing frontend source, run `npm.cmd ci` and `npm.cmd run build` in the project root with Node.js 22.12+ or 24.
