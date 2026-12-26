ADAPT
Speak. Understand. Stay on Track.

ADAPT is a local web app that helps people follow a conversation, notice topic changes and remember commitments. It transcribes speech as you talk, shows feedback on your speaking patterns and turns possible follow-ups into tasks you can review.

For example, say “I need to submit my project report by Friday.” After the session, ADAPT can suggest Submit my project report with Friday as the deadline. You can correct the date, choose a reminder and accept the task.
Features
- Live transcription — Speak into your microphone or type a message to try the app without audio.
- Topic tracking — See when a statement appears to move away from the conversation topic.
- Speech feedback — Review speaking rate, filler word usage, pause frequency, topic relevance and coherence.
- Session history — Search previous conversations, correct transcript errors and recalculate results.
- Tasks and reminders — Review suggested commitments, set alerts, snooze reminders for ten minutes or mark tasks complete.
How it works
Component	Role
React, Vite and Recharts	Conversation interface, dashboard and charts
Python and Flask	Serve the web app and coordinate analysis
Vosk	Transcribe live microphone input locally
Sentence Transformers and MiniLM	Compare sentence meanings to detect topic changes
PostgreSQL	Store sessions, transcripts, metrics and tasks
Ollama and Qwen2.5 3B	Optionally generate summaries and task suggestions
Deepgram	Optionally transcribe uploaded audio clips
Getting started on Windows
Install PostgreSQL and Miniconda or Anaconda. Start the PostgreSQL service and open Anaconda PowerShell in the project root, where package.json is located.
1. Install Python dependencies
conda create -n neuroclarity python=3.11 -y
conda activate neuroclarity
python -m pip install -r backend/requirements-audio.txt
2. Build the interface
If you already have dist/index.html from the packaged ZIP, skip this step. For a fresh Git clone, install Node.js with npm and run the following commands. Repeat them after changing the frontend.
npm ci
npm run build
3. Start ADAPT
python -u backend/app.py
On first launch, enter your PostgreSQL administrator password when prompted. Choose a separate password for the neuroclarity_app account. Setup creates the neuroclarity database and schema. If you already have a dedicated database, set NEUROCLARITY_DATABASE_URL in your environment before launch.

The browser opens automatically. If it doesn't, open the local URL printed in the terminal. Keep the terminal open while using the app. The speech and topic models need internet access on first use.

On later runs, double-click Start_NeuroClarity.cmd or activate the Conda environment and run the Python command again.
Try a reminder
1. Start a conversation with Tasks & reminders enabled.
2. With the microphone off, type “I need to submit my project report by Friday.” Press Enter and wait for the text to appear.
3. Select Stop and wait for processing to finish.
4. Open View session tasks → Review. Check the suggested action and date.
5. Choose In 1 minute and Accept task. Leave the app running to see the alert.
Optional AI features
For local summaries and task extraction, install and start Ollama and download the model once.
ollama pull qwen2.5:3b
If Ollama is unavailable or returns unusable output, the app uses English rules for basic task suggestions. This mode does not generate an AI summary.

For uploaded audio transcription, set DEEPGRAM_API_KEY in your environment. This sends clips to Deepgram. Live microphone transcription uses Vosk and requires no API key.
Run the task tests
From the project root with the Conda environment active, run the following commands.
cd backend
python -m unittest todo.test_tasks todo.test_processing
cd ..
Privacy and limitations
- This is a single-profile application. Anyone using the same installation can access its saved history.
- Keep backend/sessions.json, debug audio, database backups, passwords and API keys out of Git. The app imports legacy session history from that JSON file on startup if present.
- Reminders require the server to be running. Pending alerts are checked when it restarts.
- Speech recognition and task extraction can make mistakes. Review deadlines and ownership before accepting tasks. Speech scores are
