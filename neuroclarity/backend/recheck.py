"""Read a saved take continuously to get an independent transcript."""
import argparse
from pathlib import Path
from faster_whisper import WhisperModel
import subprocess
import imageio_ffmpeg
import numpy as np
from transcription import level_speech

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--model", default="medium.en")
    args = parser.parse_args()
    if not args.recording.is_file():
        parser.error("Select an existing recording.")
    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    pcm = subprocess.check_output([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error",
        "-i", str(args.recording), "-ac", "1", "-ar", "16000", "-f", "f32le", "pipe:1"])
    audio = np.frombuffer(pcm, dtype="<f4").copy()
    del pcm
    # Level in bounded blocks, retaining every sample for a continuous decode.
    block = 16000 * 60
    for start in range(0, len(audio), block):
        audio[start:start+block] = level_speech(audio[start:start+block])
    segments, _ = model.transcribe(audio, language="en", beam_size=5,
                                   vad_filter=False, condition_on_previous_text=False,
                                   word_timestamps=True)
    for segment in segments:
        print(f"[{segment.start:.1f}-{segment.end:.1f} s] {segment.text.strip()}",flush=True)

if __name__=="__main__":
    main()
