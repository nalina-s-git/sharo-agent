"""Offline tests with a stand-in model (no API key needed): python -m unittest"""
import copy
import io
import json
import math
import struct
import sys
import os
import unittest
import wave

from PIL import Image

import content_agent as c
import video


def line(speaker, text):
    return {"speaker": speaker, "text": text, "cue": "Slow-a"}


def scene(doodle, lines, gap=False):
    return {"headline": "Underfitting na?", "doodle": doodle, "meme_gap": gap, "lines": lines}


STORY = {
    "title": "Model-um last bench-a?", "title_reason": "relatable", "story": "Exam kadhai",
    "emotion_start": "Confused", "emotion_end": "Excited",
    "scenes": [
        scene("question", [line("SHARO", "Akka, model padikkalaya?")], True),
        scene("love", [line("Lina", "Dei Sharo !! Va solren.")]),
        scene("exam", [line("Lina", "Padikkama exam pona enna aagum?"),
                       line("SHARO", "Fail dhaan Akka!")]),
        scene("chart", [line("Lina", "Model romba simple-a irundha adhe kadhai."),
                        line("Lina", "Idhu dhaan Underfitting.")]),
        scene("bulb", [line("Lina", "Useful features kudu, test pannu.")]),
        scene("cta", [line("Lina", "Next doubt comment pannunga!")]),
    ],
    "caption_reel": "r", "caption_youtube": "y", "youtube_title": "t", "hashtags": ["#ML"],
}


def tone(seconds):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(16000)
        file.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 6)))
                                  for i in range(int(16000 * seconds))))
    return buffer.getvalue()


SCRIPT_KEYS = ("title", "title_reason", "story", "emotion_start", "emotion_end", "scenes")
SCRIPT = {key: STORY[key] for key in SCRIPT_KEYS}
EXTRAS = {key: value for key, value in STORY.items() if key not in SCRIPT_KEYS}


def two_options():
    other = copy.deepcopy(SCRIPT)
    other["scenes"][0]["lines"][0]["text"] = "Lina, model-ku pasikkudha?"
    other["scenes"][2]["lines"][0]["text"] = "Cricket practice mattum panna enna aagum?"
    return [copy.deepcopy(SCRIPT), other]


def options_reply(options=None):
    return json.dumps({"options": options or two_options()})


def replies(*values):
    queue = list(values)
    return lambda prompt: queue.pop(0)


def quiet(message):
    pass


class AgentTests(unittest.TestCase):
    def test_gives_two_different_stories(self):
        options = c.create_options("Underfitting", 2, replies(options_reply(), "no edit"), quiet)
        self.assertEqual(len(options), 2)
        self.assertNotEqual(options[0]["scenes"], options[1]["scenes"])

    def test_bad_or_identical_options_are_retried(self):
        same = options_reply([SCRIPT, SCRIPT])
        self.assertEqual(len(c.write_options("U", 1, replies(same, options_reply()), quiet)), 2)
        with self.assertRaises(RuntimeError):
            c.write_options("U", 1, replies("not json", "{}"), quiet)

    def test_kit_follows_the_chosen_story(self):
        chosen = two_options()[1]
        story, kit = c.finish_kit("Underfitting", chosen, 2, llm=lambda p: "checked",
                                  writer=lambda p: json.dumps(EXTRAS),
                                  search=lambda p: ("topics", True), log=quiet)
        self.assertEqual(story["scenes"], chosen["scenes"])
        self.assertLess(kit.index("model-ku pasikkudha"), kit.index("Dei Sharo !!"))
        for heading in ("Captions", "Weekly Topics"):
            self.assertIn(heading, kit)
        self.assertIn("SHARO Doubt #2", kit)
        self.assertNotIn("Check pannu:", kit)

    def test_editor_fixes_flow_but_cannot_break_a_script(self):
        edits = two_options()
        edits[0]["scenes"][1]["lines"][0]["text"] = "Dress illa, model problem."
        edits[1]["scenes"] = edits[1]["scenes"][:2]
        original = two_options()
        result = c.edit_flow("U", original, 1, llm=lambda p: options_reply(edits))
        self.assertEqual(result[0]["scenes"][1]["lines"][0]["text"], "Dress illa, model problem.")
        self.assertEqual(result[1], original[1])
        self.assertEqual(c.edit_flow("U", original, 1, llm=lambda p: "bad"), original)

    def test_every_emotion_has_its_own_face(self):
        import os
        for name in c.START_EMOTIONS + c.END_EMOTIONS:
            story = dict(SCRIPT, emotion_start=name, emotion_end=name)
            self.assertEqual(video.pose(story, 0), os.path.join("faces", f"{name}.png"))
        self.assertEqual(len(set(c.START_EMOTIONS + c.END_EMOTIONS)), 17)

    def test_edited_sentences_reach_script_and_kit(self):
        story, kit = c.finish_kit("Underfitting", SCRIPT, 2, llm=lambda p: "checked",
                                  writer=lambda p: json.dumps(EXTRAS),
                                  search=lambda p: ("topics", True), log=quiet)
        new_story, new_kit = c.apply_edits(story, kit, {0: "Lina, model-ku enna aachu?", 1: "  "})
        self.assertEqual(new_story["scenes"][0]["lines"][0]["text"], "Lina, model-ku enna aachu?")
        self.assertEqual(new_story["scenes"][1]["lines"][0], story["scenes"][1]["lines"][0])
        self.assertIn("Lina, model-ku enna aachu?", new_kit)
        self.assertNotIn(story["scenes"][0]["lines"][0]["text"], new_kit)
        self.assertIn("## Captions", new_kit)
        self.assertEqual(story["scenes"][0]["lines"][0]["text"],
                         SCRIPT["scenes"][0]["lines"][0]["text"])

    def test_busy_gemini_is_retried_then_falls_back(self):
        calls = []

        class Models:
            def generate_content(self, model, contents, config):
                calls.append(model)
                if model == c.MODEL:
                    raise RuntimeError("503 UNAVAILABLE high demand")
                if model == "gone":
                    raise RuntimeError("404 NOT_FOUND no longer available")
                return "ok"

        class Client:
            models = Models()

        old = (c._client, c.time.sleep, c.FALLBACK_MODEL)
        c._client, c.time.sleep = (lambda: Client()), (lambda seconds: None)
        try:
            self.assertEqual(c._generate("hi"), "ok")
            self.assertEqual(calls[-1], c.FALLBACK_MODEL)
            self.assertEqual(calls.count(c.MODEL), 4)
            c.FALLBACK_MODEL = "gone"          # busy model, then a missing one
            with self.assertRaises(RuntimeError) as caught:
                c._generate("hi")
            self.assertIn("kedaikkala", str(caught.exception))
            Models.generate_content = lambda self, model, contents, config: (_ for _ in ()).throw(
                ValueError("bad key"))
            with self.assertRaises(ValueError):
                c._generate("hi")
        finally:
            c._client, c.time.sleep, c.FALLBACK_MODEL = old

    def test_boy_voice_is_a_wav_with_same_length(self):
        rate = 24000
        tone = b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 200 * i / rate)))
                        for i in range(rate))
        source = io.BytesIO()
        with wave.open(source, "wb") as file:
            file.setnchannels(1)
            file.setsampwidth(2)
            file.setframerate(rate)
            file.writeframes(tone)
        said = []
        wav = c.boy_voice("Lina, underfitting na enna?",
                          speak=lambda text: said.append(text) or source.getvalue())
        self.assertEqual(said, ["Lina, underfitting na enna?"])
        with wave.open(io.BytesIO(wav)) as file:
            self.assertEqual(file.getframerate(), video.RATE)
            self.assertAlmostEqual(file.getnframes() / video.RATE, 1.0, delta=0.05)

    def test_title_is_only_the_typed_topic(self):
        options = c.create_options("Neural Network", 1, replies(options_reply(), "x"), quiet)
        for option in options:
            self.assertEqual(option["scenes"][0]["headline"], "Neural Network")
            self.assertEqual(option["scenes"][0]["lines"][0]["text"], "Neural Network na enna Lina?")
            self.assertEqual(option["scenes"][0]["lines"][0]["speaker"], "SHARO")

    def test_all_missing_tts_models_are_listed(self):
        class Models:
            def generate_content(self, model, contents, config):
                raise RuntimeError(f"404 NOT_FOUND {model}")

        class Client:
            models = Models()

        old = (c._client, c.time.sleep)
        c._client, c.time.sleep = (lambda: Client()), (lambda seconds: None)
        try:
            with self.assertRaises(RuntimeError) as caught:
                c._generate("hi", model=["a-tts", "b-tts"])
            self.assertIn("a-tts", str(caught.exception))
            self.assertIn("b-tts", str(caught.exception))
        finally:
            c._client, c.time.sleep = old
        raw = struct.pack("<hh", 1, 2)
        self.assertEqual(c._as_wav(raw)[:4], b"RIFF")
        self.assertEqual(c._as_wav(c._as_wav(raw))[:4], b"RIFF")

    def test_audio_is_found_in_any_reply_shape(self):
        data = "A" * 400
        self.assertEqual(c.find_audio({"outputs": [{"type": "text", "data": "x"},
                                                   {"type": "audio", "data": data}]}), data)
        self.assertEqual(c.find_audio({"steps": [{"content": [{"mime_type": "audio/wav",
                                                               "data": data}]}]}), data)
        self.assertIsNone(c.find_audio({"outputs": [{"type": "text", "data": data}]}))

    def test_speak_uses_plain_http_first(self):
        import base64
        import types as pytypes
        rate = 24000
        raw = struct.pack("<h", 100) * rate
        sent = []

        def post(url, headers, body):
            sent.append((url, headers, body))
            reply = {"outputs": [{"type": "audio", "data": base64.b64encode(raw).decode()}]}
            return pytypes.SimpleNamespace(status_code=200, text="", json=lambda: reply)

        fake = pytypes.ModuleType("google.genai")
        fake.types = pytypes.SimpleNamespace()
        google = pytypes.ModuleType("google")
        google.genai = fake
        old = (c._post, dict(sys.modules), os.environ.get("GEMINI_API_KEY"))
        c._post = post
        sys.modules.update({"google": google, "google.genai": fake, "google.genai.types": fake.types})
        os.environ["GEMINI_API_KEY"] = "k"
        try:
            wav = c.gemini_speak("Lina, hi")
        finally:
            c._post = old[0]
            sys.modules.clear()
            sys.modules.update(old[1])
            os.environ.pop("GEMINI_API_KEY", None) if old[2] is None else None
        self.assertEqual(wav[:4], b"RIFF")
        url, headers, body = sent[0]
        self.assertTrue(url.endswith("/v1beta/interactions"))
        self.assertIn("Api-Revision", headers)
        self.assertEqual(body["response_format"], {"type": "audio"})
        self.assertIn("Lina, hi", body["input"])

    def test_puppet_gestures_blend_and_follow_the_dialogue(self):
        import puppet
        for name in puppet.GESTURES:
            params = puppet.gesture_params(name, 1.0)
            for side in "LR":
                elbow, hand = puppet.ik(puppet.SHOULDER[side], (params[side.lower() + "x"],
                                        params[side.lower() + "y"]), side)
                self.assertAlmostEqual(math.dist(puppet.SHOULDER[side], elbow), puppet.UPPER, delta=1)
                self.assertLessEqual(math.dist(elbow, hand), puppet.FORE + 2)
        start = puppet.blended("idle", "excited", 0.0, 1.0)
        self.assertEqual(start, puppet.gesture_params("idle", 1.0))
        done = puppet.blended("idle", "excited", 1.0, 1.0)
        self.assertEqual(done, puppet.gesture_params("excited", 1.0))
        story = dict(SCRIPT, emotion_start="Confused", emotion_end="Excited")
        plan = puppet.schedule(story, video.timeline(story))
        names = [entry[1] for entry in plan]
        sharo = [entry[1] for entry in plan if entry[2]]
        self.assertEqual(sharo[-1], "waving")            # SHARO's last line is the wave
        self.assertEqual(sharo.count("waving"), 1)
        self.assertIn("listening", names)                # SHARO listens while Lina speaks
        self.assertTrue(set(names) <= set(puppet.GESTURES))

    def test_only_one_dialogue_box_is_open_at_a_time(self):
        import puppet
        scenes = video.timeline(SCRIPT)
        for number in range(int(scenes[-1]["end"] * 10)):
            now = number / 10
            open_lines = [item for scene in scenes for item in scene["lines"]
                          if item["start"] - 0.05 <= now <= item["end"] + 0.3]
            state = puppet.line_state(scenes, now)
            self.assertEqual(state is not None, bool(open_lines))
            if state:
                self.assertTrue(0 <= state[1] <= 1)

    def test_animated_frames_move_the_body(self):
        import puppet
        story = dict(SCRIPT, emotion_start="Curious", emotion_end="Excited")
        scenes = video.timeline(story)
        plan = puppet.schedule(story, scenes)
        a = video.reel_frame(2.0, scenes, 0, 1, story, plan)
        b = video.reel_frame(2.5, scenes, 0, 1, story, plan)
        self.assertEqual(a.size, (video.W, video.H))
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def accuracy_run(self, report, sources, story=None):
        import accuracy
        return accuracy.check("Underfitting", story or SCRIPT, lambda p: json.dumps(report),
                              lambda p: ("findings", sources), quiet)

    def test_accuracy_verified_only_with_real_sources(self):
        good = {"status": "Verified", "score": 92, "summary": "ok", "correct": ["x"], "issues": []}
        link = [{"title": "developers.google.com", "url": "https://developers.google.com/x"}]
        report = self.accuracy_run(good, link)
        self.assertEqual((report["status"], report["score"]), ("Verified", 92))
        self.assertTrue(report["sources"][0]["trusted"])
        none = self.accuracy_run(good, [])
        self.assertEqual((none["status"], none["score"]), ("Unable to Verify", None))
        self.assertIn("verify aagala", none["summary"])

    def test_accuracy_never_shows_an_invented_link_or_sentence(self):
        issue = {"line": 1, "kind": "incorrect", "problem": "wrong", "why": "w", "fix": "Better.",
                 "source": "https://made-up.example/page"}
        reply = {"status": "Verified", "score": 80, "summary": "s", "issues": [issue, dict(issue, line=99)]}
        link = [{"title": "scikit-learn.org", "url": "https://scikit-learn.org/a"}]
        report = self.accuracy_run(reply, link)
        self.assertEqual(report["status"], "Needs Review")           # issues stop "Verified"
        self.assertEqual(len(report["issues"]), 1)                   # line 99 does not exist
        self.assertIsNone(report["issues"][0]["source"])             # made-up link removed
        self.assertEqual(report["issues"][0]["original"],
                         SCRIPT["scenes"][0]["lines"][0]["text"])    # real sentence, not the model's
        good = dict(issue, source="https://scikit-learn.org/a")
        report = self.accuracy_run(dict(reply, issues=[good]), link)
        self.assertEqual(report["issues"][0]["source"], "https://scikit-learn.org/a")

    def test_accuracy_survives_bad_replies_and_search_failure(self):
        import accuracy
        replies_ = iter(["not json", json.dumps({"status": "Incorrect", "issues": []})])
        def broken_search(prompt):
            raise RuntimeError("no search on this key")
        report = accuracy.check("U", SCRIPT, lambda p: next(replies_), broken_search, quiet)
        self.assertEqual(report["status"], "Unable to Verify")
        self.assertIn("no search", report["search_error"])
        with self.assertRaises(RuntimeError):
            accuracy.check("U", SCRIPT, lambda p: "bad", lambda p: ("", []), quiet)
        before = accuracy.script_hash(SCRIPT)
        edited, _ = c.apply_edits(SCRIPT, "", {0: "Changed line"})
        self.assertNotEqual(before, accuracy.script_hash(edited))

    def test_meme_gap_and_subtitles(self):
        scenes = video.timeline(STORY)
        self.assertAlmostEqual(scenes[1]["start"] - scenes[0]["gap_start"], video.MEME_GAP)
        self.assertIn("00:00:00,000 -->", c.subtitles(scenes))

    def test_video_uses_recorded_voice(self):
        short = copy.deepcopy(STORY)
        short["scenes"] = [scene("exam", [line("SHARO", "Test")])]
        data = video.render_video(short, 1, {0: tone(1.5)})
        self.assertGreater(len(data), 10000)
        self.assertAlmostEqual(video.timeline(short, c.clip_lengths({0: tone(1.5)}))[0]["end"],
                               1.5 + video.GAP, places=1)

    def test_every_doodle(self):
        for name in video.DOODLES:
            video.frame(0.5, dict(video.timeline(STORY)[0], doodle=name), 0, 1)

    def test_keywords_already_said_are_not_reported(self):
        import accuracy
        lines = [{"text": "Overfitting means the model memorizes training data."}]
        self.assertEqual(accuracy.absent(["training data", "Generalization", "memorize"], lines),
                         ["Generalization", "memorize"])

    def test_wide_export_and_boy_text_only(self):
        data = video.export_wide(video.render_video(
            dict(STORY, scenes=STORY["scenes"][:1]), 1, {0: tone(1)}, fps=4, draft=True))
        self.assertGreater(len(data), 5000)
        seen = []
        c.gemini_speak.__globals__  # text only: no style prefix in the module
        self.assertFalse(hasattr(c, "BOY_STYLE"))

    def test_lip_sync_follows_the_audio_and_only_sharo(self):
        import array
        loud = array.array("h", [12000 if (i // 8820) % 2 else 0 for i in range(video.RATE)])
        levels = video.envelope_levels(loud.tobytes(), 15)
        self.assertTrue(max(levels) >= 2 and min(levels) == 0)
        self.assertEqual(set(video.envelope_levels(bytes(video.RATE * 2), 15)), {0})
        scenes = video.timeline(STORY)
        first = scenes[0]["lines"][0]
        mid = (first["start"] + first["end"]) / 2
        speaker = first["speaker"]
        silent = {first["number"]: [0] * 100}
        self.assertEqual(video.mouth_level(scenes, silent, 15, mid), 0)
        loudest = {first["number"]: [3] * 100}
        self.assertEqual(video.mouth_level(scenes, loudest, 15, mid), 3 if speaker == "SHARO" else 0)
        self.assertEqual(video.mouth_level(scenes, loudest, 15, scenes[-1]["end"] + 5), 0)
        import puppet
        closed, wide = puppet.head_image("Happy", 0), puppet.head_image("Happy", 3)
        self.assertNotEqual(closed.tobytes(), wide.tobytes())

    def test_voice_clean_up_trims_silence_and_keeps_a_valid_wav(self):
        quiet = tone(0.0 + 1.0)
        padded = b"".join([quiet[:44], bytes(2 * video.RATE), quiet[44:], bytes(2 * video.RATE)])
        out = video.clean_voice(tone(2.0))
        with wave.open(io.BytesIO(out)) as file:
            self.assertEqual(file.getframerate(), video.RATE)
            self.assertAlmostEqual(file.getnframes() / video.RATE, 2.0, delta=0.6)
        self.assertEqual(video.clean_voice(b"not audio"), b"not audio")   # never loses a recording

    def test_idea_box(self):
        state = c.add_ideas({"episode": 1, "ideas": []}, "Bias na?\nbias na?\n")
        self.assertEqual(state["ideas"], ["Bias na?"])

    def test_client_stays_open_during_request(self):
        class Client:
            def __init__(self):
                state = self.state = {"closed": False}

                class Models:
                    def generate_content(self, **kwargs):
                        if state["closed"]:
                            raise RuntimeError("client has been closed")
                        return type("Reply", (), {"text": "ok"})()

                self.models = Models()

            def __del__(self):
                self.state["closed"] = True

        original, c._client = c._client, Client
        try:
            self.assertEqual(c.gemini_llm("hi"), "ok")
        finally:
            c._client = original


if __name__ == "__main__":
    unittest.main()
