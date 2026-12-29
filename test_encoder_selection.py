"""Encoder-selection regression tests: probe, order, metadata and CPU fallback."""
import shutil
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pilot_edit as edit


def ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-filter_threads", "1", "-y",
                    *map(str, args)], check=True, stdout=subprocess.DEVNULL)


class EncoderSelectionTests(unittest.TestCase):
    def tearDown(self):
        edit._encoder_available.cache_clear()
        edit._benchmark_encoder.cache_clear()

    def test_cpu_mode_skips_hardware_probes(self):
        with patch.object(edit, "_encoder_available") as available:
            args, chosen, trace = edit._select_encoder("cpu")
        self.assertEqual(chosen, "libx264")
        self.assertEqual(args, edit._ENCODER_ARGS["cpu"])
        available.assert_not_called()
        self.assertEqual([entry["status"] for entry in trace], ["requested"])

    def test_forced_hardware_mode_uses_it_when_available(self):
        measurement = {"cpu_seconds": 2.0, "hardware_seconds": 1.0}
        for name in ("qsv", "nvenc"):
            with self.subTest(name=name), patch.object(edit, "_encoder_available", return_value=True) as available, \
                 patch.object(edit, "_benchmark_encoder", return_value=measurement) as benchmark:
                args, chosen, trace = edit._select_encoder(name)
                available.assert_called_once_with(name)
                benchmark.assert_called_once_with(name)
                self.assertEqual(chosen, name)
                self.assertEqual(args, edit._ENCODER_ARGS[name])
                self.assertEqual(trace, [{"mode": name, "status": "available"},
                                         {"mode": name, "status": "benchmarked", "measurement": measurement}])

    def test_auto_uses_cpu_even_when_hardware_available_or_legacy_opt_in_set(self):
        for legacy in ("", "1"):
            with self.subTest(legacy=legacy), patch.dict(os.environ, {"CLIPOPS_AUTO_QSV": legacy}), \
                 patch.object(edit, "_encoder_available", return_value=True) as available, \
                 patch.object(edit, "_benchmark_encoder") as benchmark:
                args, chosen, trace = edit._select_encoder("auto")
                available.assert_not_called()
                benchmark.assert_not_called()
                self.assertEqual(chosen, "libx264")
                self.assertEqual(args, edit._ENCODER_ARGS["cpu"])
                self.assertEqual(trace, [{"mode": "cpu", "status": "default"}])

    def test_forced_hardware_unavailable_falls_back_to_cpu(self):
        for name in ("qsv", "nvenc"):
            with self.subTest(name=name), patch.object(edit, "_encoder_available", return_value=False) as available, \
                 patch.object(edit, "_benchmark_encoder") as benchmark:
                args, chosen, trace = edit._select_encoder(name)
                available.assert_called_once_with(name)
                benchmark.assert_not_called()
                self.assertEqual((chosen, args), ("libx264", edit._ENCODER_ARGS["cpu"]))
                self.assertEqual(trace, [{"mode": name, "status": "unavailable"},
                                         {"mode": "cpu", "status": "fallback"}])

    def test_hardware_benchmark_failure_falls_back_to_cpu(self):
        for name in ("qsv", "nvenc"):
            with self.subTest(name=name), patch.object(edit, "_encoder_available", return_value=True), \
                 patch.object(edit, "_benchmark_encoder", return_value=None):
                args, chosen, trace = edit._select_encoder(name)
                self.assertEqual((chosen, args), ("libx264", edit._ENCODER_ARGS["cpu"]))
                self.assertEqual([row["status"] for row in trace], ["available", "benchmark_failed", "fallback"])

    def test_benchmark_measures_matching_cpu_and_hardware_and_caches_result(self):
        edit._benchmark_encoder.cache_clear()
        with patch.object(edit, "_local_run") as run, \
             patch.object(edit.time, "perf_counter", side_effect=[10.0, 12.0, 20.0, 21.0]):
            result = edit._benchmark_encoder("qsv")
            cached = edit._benchmark_encoder("qsv")
        self.assertEqual(result, cached)
        self.assertEqual(result["cpu_seconds"], 2.0)
        self.assertEqual(result["hardware_seconds"], 1.0)
        self.assertEqual(result["cpu_over_hardware"], 2.0)
        self.assertEqual(run.call_count, 2)
        for call in run.call_args_list:
            args = call.args[0]
            self.assertIn("testsrc2=size=1280x720:rate=24:duration=2", args)
            self.assertEqual(args[args.index("-frames:v") + 1], "48")
            self.assertEqual(call.kwargs["timeout"], 30)
        self.assertIn("libx264", run.call_args_list[0].args[0])
        self.assertIn("h264_qsv", run.call_args_list[1].args[0])

    def test_benchmark_returns_failure_if_an_encode_fails(self):
        with patch.object(edit, "_local_run", side_effect=[None, RuntimeError("no device")]), \
             patch.object(edit.time, "perf_counter", side_effect=[10.0, 12.0, 20.0]):
            self.assertIsNone(edit._benchmark_encoder("nvenc"))

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            edit._select_encoder("gpuz")

    def test_probe_uses_real_one_frame_encode(self):
        edit._encoder_available.cache_clear()
        calls = []
        def fake_run(args, **kwargs):
            calls.append((args, kwargs))
        with patch.object(edit, "_local_run", side_effect=fake_run):
            self.assertTrue(edit._encoder_available("qsv"))
        self.assertIn("h264_qsv", calls[0][0])
        self.assertEqual(calls[0][1]["timeout"], 15)

    def test_probe_outcomes_are_cached(self):
        edit._encoder_available.cache_clear()
        calls = []

        def fail_once(args, **kwargs):
            calls.append(args)
            raise RuntimeError("no device")

        with patch.object(edit, "_local_run", side_effect=fail_once):
            self.assertFalse(edit._encoder_available("nvenc"))
            self.assertFalse(edit._encoder_available("nvenc"))
        self.assertEqual(len(calls), 1)
        edit._encoder_available.cache_clear()


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg toolchain required")
class EncoderRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.source = cls.root / "source.mp4"
        ffmpeg("-f", "lavfi", "-i", "testsrc2=s=320x180:r=12", "-t", "3",
               "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p", cls.source)
        cls.rows = [{"start": 0, "end": 1, "text": "encoder probe"}]

    def test_cpu_render_records_encoder_metadata(self):
        result = edit.render(self.source, self.root / "cpu.mp4", 0, 1, self.rows,
                             resolution=720, encoder="cpu")
        self.assertEqual(result["encoder"], "libx264")
        self.assertEqual(result["encoder_requested"], "cpu")
        self.assertEqual(result["encoder_probes"][0]["status"], "requested")

    def test_auto_render_uses_cpu_without_probing_hardware(self):
        with patch.object(edit, "_encoder_available", return_value=True) as available, \
             patch.object(edit, "_benchmark_encoder") as benchmark:
            result = edit.render(self.source, self.root / "auto.mp4", 0, 1, self.rows,
                                 resolution=720, encoder="auto")
        available.assert_not_called()
        benchmark.assert_not_called()
        self.assertEqual(result["encoder"], "libx264")
        self.assertEqual(result["encoder_requested"], "auto")
        self.assertEqual(result["encoder_probes"], [{"mode": "cpu", "status": "default"}])

    def test_runtime_hardware_failure_falls_back_to_cpu(self):
        real_run = edit._local_run
        attempts = []

        def flaky_run(args, **kwargs):
            if "-c:v" in args and "h264_qsv" in args:
                attempts.append("qsv")
                if len(attempts) == 1:
                    raise RuntimeError("simulated QSV device loss")
            return real_run(args, **kwargs)

        with patch.object(edit, "_encoder_available", return_value=True), \
             patch.object(edit, "_benchmark_encoder", return_value={"cpu_seconds": 2, "hardware_seconds": 1}), \
             patch.object(edit, "_local_run", side_effect=flaky_run):
            result = edit.render(self.source, self.root / "fallback.mp4", 0, 1, self.rows,
                                 resolution=720, encoder="qsv")
        self.assertEqual(attempts, ["qsv"])
        self.assertEqual(result["encoder"], "libx264")
        self.assertEqual(result["encoder_requested"], "qsv")
        self.assertTrue((self.root / "fallback.mp4").exists())

    def test_unknown_encoder_rejected_before_render(self):
        with self.assertRaises(ValueError):
            edit.render(self.source, self.root / "bad.mp4", 0, 1, self.rows,
                        resolution=720, encoder="gpuz")


if __name__ == "__main__":
    unittest.main()
