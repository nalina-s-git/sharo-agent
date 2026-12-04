# Doodle with ML - SHARO Agent

Give it an AI/ML topic. It writes 2 story-framed options with draft reels. You pick
one, then it builds captions, subtitles and kit, takes your recorded
voice over, reviews how natural it sounds and builds the final video.

## Workflow

1. **Writer** (Gemini, JSON output): 2 different stories, each with a beginning,
   problem, turning point, solution and ending, where every line builds on the last.
2. **Flow editor** (second pass): fixes unrelated lines and unclear Tanglish.
3. **Validation** (Python): structure, speakers and emotions are checked; line
   length and duration trigger one retry.
4. **You choose** Story A or B from the draft videos.
5. **Kit** for the chosen story: captions, hashtags, weekly topics.
6. **Renderer** (Pillow + FFmpeg): frames, voice track, MP4 (Instagram 9:16 and YouTube 16:9), subtitles.
7. **Voices**: Lina's lines are recorded by you (retake any line). SHARO's lines use a
   Gemini text to speech boy voice; edit the spelling of a line to fix pronunciation.
8. **Voice coach** (Gemini audio input): feedback on Lina's recorded lines.

## Run

    python -m pip install -r requirements.txt
    export GEMINI_API_KEY="your-key"      # PowerShell: $env:GEMINI_API_KEY="your-key"
    python -m streamlit run content_agent.py

## Tests (no API key needed)

    python -m unittest

## Technical Accuracy Checker

`accuracy.py` + the "Check Technical Accuracy" button (Story A/B and after selecting).
Gemini Google Search results are used as sources; only links the search really returned are
shown. With no sources the status is "Unable to Verify" and there is no score. Every
correction is accepted or rejected by you; nothing is changed automatically.

## Animation

SHARO is a 2D puppet (`puppet.py`): head, body and two arms with inverse kinematics, nine
gestures (idle, asking, explaining, thinking, confused, excited, surprised, listening,
waving) that follow who is speaking and the story's emotions. One neon dialogue box is
open at a time. This is not a rigged 3D model; real 3D needs a GLB model made elsewhere.

## Settings (optional environment variables)

- `SHARO_VOICE` (default Puck) and `SHARO_PITCH` (default 1.12) change SHARO's voice.
- `GEMINI_MODEL`, `GEMINI_FALLBACK_MODEL`, `GEMINI_TTS_MODEL` change the models. A busy or removed
  model (503) is retried, then the fallback model is used.

## Limitations

- Doodles come from a fixed set of drawings in `video.py`.
- The mascot has 17 faces (`faces/`, made by `make_faces.py`). Only the face changes;
  the body is a plain pose with the arms down.
- The boy voice is an adult Gemini voice with a child-like style and pitch, not a real
  12 year old.
- Background music and memes are added at upload or in an editor.
- Tests use a stand-in model.

Font: Comic Relief (SIL Open Font License, see `fonts/OFL.txt`).

Lip sync: SHARO's mouth opens and closes with the loudness of his voice clip (drafts flap at a speaking rhythm). Lina has no on-screen body, so only SHARO's lines move a mouth.

Voice clean-up: your recorded Lina lines are cleaned automatically (noise reduced, silence trimmed, loudness matched to SHARO). Untick the box in Voice over to use the raw recording.
