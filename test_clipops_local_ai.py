"""Hermetic tests for the optional local Ollama bridge."""
import unittest
from unittest.mock import patch

import clipops_local_ai as local_ai


class LocalAITests(unittest.TestCase):
    def test_status_is_loopback_only_and_does_not_trigger_downloads(self):
        with patch.object(local_ai, "_request", side_effect=[
            {"version": "0.18.0"},
            {"models": [{"name": "qwen3.5:4b", "size": 4_000_000_000, "digest": "a" * 64}]},
        ]) as request:
            result = local_ai.check_status()
        self.assertTrue(result["available"])
        self.assertTrue(result["model_installed"])
        self.assertEqual(result["network_scope"], "loopback_only")
        self.assertFalse(result["downloads_started"])
        self.assertEqual(result["external_calls"], 0)
        self.assertEqual(request.call_count, 2)

    def test_unavailable_ollama_returns_clear_status_without_raising(self):
        with patch.object(local_ai, "_request", side_effect=local_ai.LocalAIError("offline")):
            result = local_ai.check_status()
        self.assertFalse(result["available"])
        self.assertFalse(result["model_installed"])
        self.assertEqual(result["external_calls"], 0)

    def test_transcript_payload_uses_only_selected_clip_time_range(self):
        segments = [
            {"start": 0, "end": 1, "text": "Outside opening"},
            {"start": 2, "end": 3, "text": "Selected phrase"},
            {"start": 4, "end": 5, "text": "Selected payoff"},
            {"start": 6, "end": 7, "text": "Outside ending"},
        ]
        payload = local_ai._transcript_payload(segments, {"start": 2, "end": 5})
        self.assertIn("Selected phrase", payload)
        self.assertIn("Selected payoff", payload)
        self.assertNotIn("Outside opening", payload)
        self.assertNotIn("Outside ending", payload)

    def test_creative_suggestions_require_installed_model_and_exact_phrase_anchor(self):
        status = {
            "available": True, "model_installed": True, "ollama_version": "test",
            "models": [{"name": local_ai.DEFAULT_MODEL, "size_bytes": 1}],
        }
        response = {
            "message": {
                "content": (
                    '{"hooks":["Hook one","Hook two","Hook three"],'
                    '"titles":["Title one","Title two","Title three"],'
                    '"visual_beats":['
                    '{"opening_words":"The opening claim","visual":"Large type","motion":"Fade in"},'
                    '{"opening_words":"The payoff arrives","visual":"Cut to example","motion":"Slide"},'
                    '{"opening_words":"The conclusion is clear","visual":"End card","motion":"Hold"}]}'
                )
            }
        }
        segments = [
            {"start": 0, "end": 1, "text": "The opening claim"},
            {"start": 2, "end": 3, "text": "The payoff arrives"},
            {"start": 4, "end": 5, "text": "The conclusion is clear"},
        ]
        with patch.object(local_ai, "check_status", return_value=status), \
             patch.object(local_ai, "_request", return_value=response) as request:
            result = local_ai.generate_clip_ideas(segments)
        payload = request.call_args.args[1]
        self.assertEqual(payload["keep_alive"], "30s")
        self.assertFalse(payload["think"])
        self.assertEqual(payload["options"]["num_ctx"], 4096)
        self.assertEqual(len(result["hooks"]), 3)
        self.assertEqual(len(result["titles"]), 3)
        self.assertEqual(len(result["visual_beats"]), 3)
        self.assertTrue(result["human_review_required"])
        self.assertFalse(result["project_mutated"])
        self.assertEqual(result["external_calls"], 0)

    def test_rejects_unanchored_visual_ideas(self):
        status = {"available": True, "model_installed": True, "ollama_version": "test", "models": []}
        response = {"message": {"content": (
            '{"hooks":["a","b","c"],"titles":["a","b","c"],'
            '"visual_beats":[{"opening_words":"invented text","visual":"x","motion":"y"}]}'
        )}}
        with patch.object(local_ai, "check_status", return_value=status), \
             patch.object(local_ai, "_request", return_value=response):
            with self.assertRaises(local_ai.LocalAIError):
                local_ai.generate_clip_ideas([{"start": 0, "end": 1, "text": "Actual words only"}])

    def test_visual_anchors_cannot_reference_words_outside_selected_clip(self):
        status = {"available": True, "model_installed": True, "ollama_version": "test", "models": []}
        response = {"message": {"content": (
            '{"hooks":["a","b","c"],"titles":["a","b","c"],'
            '"visual_beats":['
            '{"opening_words":"Outside opening","visual":"x","motion":"y"},'
            '{"opening_words":"Outside middle","visual":"x","motion":"y"},'
            '{"opening_words":"Outside ending","visual":"x","motion":"y"}]}'
        )}}
        segments = [
            {"start": 0, "end": 1, "text": "Outside opening"},
            {"start": 2, "end": 3, "text": "Selected clip phrase"},
            {"start": 4, "end": 5, "text": "Outside middle"},
            {"start": 6, "end": 7, "text": "Outside ending"},
        ]
        with patch.object(local_ai, "check_status", return_value=status), \
             patch.object(local_ai, "_request", return_value=response):
            with self.assertRaises(local_ai.LocalAIError):
                local_ai.generate_clip_ideas(segments, {"start": 2, "end": 3})

    def test_rejects_non_configured_model_names(self):
        with self.assertRaises(local_ai.LocalAIError):
            local_ai.generate_clip_ideas(
                [{"start": 0, "end": 1, "text": "Actual words"}],
                model="another-model",
            )


if __name__ == "__main__":
    unittest.main()
