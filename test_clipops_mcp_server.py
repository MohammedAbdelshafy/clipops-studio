"""Contract tests for ClipOps' local stdio MCP bridge."""
from __future__ import annotations

import copy
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import clipops_mcp_server as mcp


PROJECT_ID = "a" * 32
PROJECT = {
    "id": PROJECT_ID,
    "name": "MCP sample",
    "status": "review",
    "style": "podcast",
    "platform": "reels",
    "audience": "general",
    "source": {
        "name": "private-source.mp4",
        "path": "/private/customer/source.mp4",
        "sha256": "secret-hash-value",
        "duration": 20.0,
        "dimensions": [1920, 1080],
    },
    "segments": [
        {
            "start": 1.0,
            "end": 4.0,
            "text": "Welcome to this useful example",
            "speaker": "Host",
            "words": [
                {"word": "Welcome", "start": 1.0, "end": 1.5},
                {"word": "to", "start": 1.5, "end": 1.7},
                {"word": "this", "start": 1.7, "end": 2.0},
                {"word": "useful", "start": 2.0, "end": 2.6},
                {"word": "example", "start": 2.6, "end": 3.1},
            ],
        },
        {"start": 7.0, "end": 9.0, "text": "A second searchable phrase"},
    ],
    "candidates": [
        {
            "id": "c01",
            "start": 1.0,
            "end": 9.0,
            "title": "Sample cut",
            "description": "A short description",
            "review": "pending",
            "rendered": False,
            "remove_ranges": [],
            "punch_ins": [],
            "render": {"output": "/private/customer/render.mp4", "duration": 8.0},
        }
    ],
    "edits": [],
}


class FakeEngine:
    def __init__(self, project=None):
        self.project = copy.deepcopy(project or PROJECT)
        self.last_updates = None
        self.lock_held = False

    def private_root(self, root):
        path = Path(root)
        path.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            path.chmod(0o700)
        except OSError:
            pass
        return path.resolve()

    @contextlib.contextmanager
    def lock(self, directory, filename):
        self.lock_held = True
        try:
            yield
        finally:
            self.lock_held = False

    def list_projects(self, root):
        return [copy.deepcopy(self.project)]

    def get_project(self, root, project_id):
        if project_id != self.project["id"]:
            raise FileNotFoundError("Project not found")
        return copy.deepcopy(self.project)

    def edit_project(self, root, project_id, **updates):
        self.last_updates = copy.deepcopy(updates)
        if "expected_transcript_sha256" in updates:
            actual = mcp._transcript_digest(self.project["segments"])
            if actual != updates["expected_transcript_sha256"]:
                raise ValueError("Transcript changed since inspection. Refresh and reconcile before editing.")
        if project_id != self.project["id"]:
            raise FileNotFoundError("Project not found")
        if "segments" in updates:
            self.project["segments"] = copy.deepcopy(updates["segments"])
        if "candidate_id" in updates:
            clip = next(c for c in self.project["candidates"]
                        if c["id"] == updates["candidate_id"])
            for key in ("start", "end", "title", "description", "cta",
                        "remove_ranges", "punch_ins"):
                if key in updates:
                    clip[key] = copy.deepcopy(updates[key])
            if any(key in updates for key in ("start", "end", "remove_ranges", "punch_ins")):
                clip["review"] = "pending"
                clip["rendered"] = False
        return copy.deepcopy(self.project)

    def get_media_path(self, root, project_id, kind="source"):
        return Path(root) / "fixture.mp4"


class MCPBridgeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.engine = FakeEngine()
        self.server = mcp.ClipOpsMCPServer(self.temp.name, engine=self.engine)

    def test_list_projects_redacts_host_paths_and_hashes(self):
        result = self.server.call_tool("list_projects", {})
        encoded = json.dumps(result)
        self.assertEqual(result["count"], 1)
        self.assertNotIn("/private/customer", encoded)
        self.assertNotIn("secret-hash-value", encoded)

    def test_get_timeline_preserves_word_timing_and_redacts_paths(self):
        result = self.server.call_tool("get_timeline", {"project_id": PROJECT_ID})
        self.assertEqual(result["word_timing"], "exact")
        self.assertEqual(result["segments"][0]["words"][0]["start"], 1.0)
        self.assertEqual(result["candidates"][0]["id"], "c01")
        encoded = json.dumps(result)
        self.assertNotIn("/private/customer", encoded)
        self.assertNotIn("secret-hash-value", encoded)

    def test_search_transcript_returns_source_timestamps(self):
        result = self.server.call_tool(
            "search_transcript", {"project_id": PROJECT_ID, "query": "useful example"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["matches"][0]["start"], 1.0)
        self.assertEqual(result["matches"][0]["end"], 4.0)

    def test_search_rejects_empty_or_excessive_query(self):
        for query in ("", "x" * (mcp.MAX_SEARCH_QUERY + 1)):
            with self.subTest(query_length=len(query)), self.assertRaises(ValueError):
                self.server.call_tool(
                    "search_transcript", {"project_id": PROJECT_ID, "query": query})

    def test_propose_cuts_are_read_only(self):
        before = copy.deepcopy(self.engine.project)
        with patch.object(mcp.pilot_intelligence, "rank_candidates",
                          return_value=[{"start": 1.0, "end": 4.0, "score": 8.2}]) as rank:
            result = self.server.call_tool("propose_cuts", {"project_id": PROJECT_ID})
        self.assertEqual(result["count"], 1)
        self.assertIn("proposals", result["note"])
        rank.assert_called_once()
        self.assertEqual(self.engine.project, before)


    def test_preview_candidate_edit_is_read_only_and_source_bounded(self):
        before = copy.deepcopy(self.engine.project)
        result = self.server.call_tool("preview_candidate_edit", {
            "project_id": PROJECT_ID, "candidate_id": "c01",
            "instruction": "start 00:02; end 00:08; title: Reviewed preview",
        })
        self.assertTrue(result["proposal_only"])
        self.assertFalse(result["proposal"]["applied"])
        self.assertEqual(result["proposal"]["proposed_updates"]["start"], 2.0)
        self.assertEqual(result["proposal"]["proposed_updates"]["end"], 8.0)
        self.assertEqual(self.engine.project, before)
        self.assertIsNone(self.engine.last_updates)
        for instruction in ("publish now", "start 99", "remove 2 to 90"):
            with self.subTest(instruction=instruction), self.assertRaises(ValueError):
                self.server.call_tool("preview_candidate_edit", {
                    "project_id": PROJECT_ID, "candidate_id": "c01",
                    "instruction": instruction,
                })

    def test_candidate_edit_requires_confirm_and_current_timing(self):
        args = {
            "project_id": PROJECT_ID, "candidate_id": "c01",
            "expected_start": 1.0, "expected_end": 9.0,
            "title": "Revised title",
        }
        with self.assertRaisesRegex(ValueError, "confirm=true"):
            self.server.call_tool("apply_candidate_edit", args)
        with self.assertRaisesRegex(ValueError, "timing changed"):
            self.server.call_tool("apply_candidate_edit", {
                **args, "confirm": True, "expected_start": 2.0})
        self.assertIsNone(self.engine.last_updates)

    def test_candidate_edit_uses_optimistic_lock_and_autosaves(self):
        args = {
            "project_id": PROJECT_ID, "candidate_id": "c01",
            "expected_start": 1.0, "expected_end": 9.0,
            "title": "Revised title", "start": 1.2, "confirm": True,
        }
        with patch.object(mcp.studio_tools, "schedule_project_autosave") as autosave:
            result = self.server.call_tool("apply_candidate_edit", args)
        self.assertEqual(result["candidate"]["title"], "Revised title")
        self.assertTrue(result["approval_reset"])
        self.assertEqual(self.engine.last_updates["expected_timing"]["start"], 1.0)
        self.assertEqual(self.engine.last_updates["candidate_id"], "c01")
        autosave.assert_called_once()

    def test_transcript_revision_requires_matching_sha_and_confirmation(self):
        current_hash = mcp._transcript_digest(self.engine.project["segments"])
        replacement = [{"start": 1.0, "end": 4.0, "text": "Corrected transcript"}]
        base_args = {
            "project_id": PROJECT_ID,
            "expected_transcript_sha256": current_hash,
            "segments": replacement,
        }
        with self.assertRaisesRegex(ValueError, "confirm=true"):
            self.server.call_tool("apply_transcript_revision", base_args)
        with self.assertRaisesRegex(ValueError, "changed since inspection"):
            self.server.call_tool("apply_transcript_revision", {
                **base_args, "confirm": True, "expected_transcript_sha256": "0" * 64})
        with patch.object(mcp.studio_tools, "schedule_project_autosave") as autosave:
            result = self.server.call_tool("apply_transcript_revision", {
                **base_args, "confirm": True})
        self.assertEqual(result["segment_count_after"], 1)
        self.assertTrue(result["approval_reset"])
        autosave.assert_called_once()

    def test_transcript_revision_detects_change_between_read_and_write(self):
        current_hash = mcp._transcript_digest(self.engine.project["segments"])
        revised = [{"start": 1.0, "end": 4.0, "text": "Agent revision"}]
        original_edit = self.engine.edit_project

        def concurrent_human_edit(root, project_id, **updates):
            self.engine.project["segments"][0]["text"] = "Human changed it first"
            return original_edit(root, project_id, **updates)

        with patch.object(self.engine, "edit_project", side_effect=concurrent_human_edit):
            with self.assertRaisesRegex(ValueError, "changed since inspection"):
                self.server.call_tool("apply_transcript_revision", {
                    "project_id": PROJECT_ID,
                    "expected_transcript_sha256": current_hash,
                    "segments": revised,
                    "confirm": True,
                })


    def test_edit_history_is_read_only_redacted_and_has_output_schema(self):
        expected = {
            "project_id": PROJECT_ID, "revision": "a" * 64,
            "undo_count": 2, "redo_count": 0,
            "latest_undo": {"revision": "c" * 32, "at": "2026-12-29T12:00:00Z",
                            "candidate": "c01", "fields": ["title"]},
            "maximum_depth": 50, "storage": "private_compressed_local_project",
            "media_included": False, "maximum_history_bytes": 268435456,
        }
        with patch.object(mcp.clipops_history, "summary", return_value=expected) as summary:
            result = self.server.call_tool("get_edit_history", {"project_id": PROJECT_ID})
        summary.assert_called_once_with(Path(self.temp.name), PROJECT_ID)
        self.assertEqual(result["undo_count"], 2)
        self.assertFalse(result["media_included"])
        self.assertNotIn("state", json.dumps(result))
        definition = next(row for row in mcp.TOOL_DEFINITIONS if row["name"] == "get_edit_history")
        self.assertEqual(definition["outputSchema"]["type"], "object")
        self.assertTrue(definition["annotations"]["readOnlyHint"])

    def test_restore_edit_history_requires_confirmation_and_revision(self):
        with self.assertRaisesRegex(ValueError, "confirm=true"):
            self.server.call_tool("restore_edit_history", {
                "project_id": PROJECT_ID, "direction": "undo",
                "expected_revision": "a" * 64, "confirm": False,
            })
        result = {
            "project": copy.deepcopy(PROJECT), "direction": "undo",
            "undo_count": 1, "redo_count": 1, "revision": "b" * 64,
            "invalidated_render_count": 1, "note": "Renders and approvals reset."
        }
        with patch.object(mcp.clipops_history, "restore", return_value=result) as restore, \
             patch.object(mcp.studio_tools, "schedule_project_autosave") as autosave:
            applied = self.server.call_tool("restore_edit_history", {
                "project_id": PROJECT_ID, "direction": "undo",
                "expected_revision": "a" * 64, "confirm": True,
            })
        restore.assert_called_once_with(
            Path(self.temp.name), PROJECT_ID, "undo", expected_revision="a" * 64)
        autosave.assert_called_once()
        self.assertNotIn("project", applied)
        self.assertEqual(applied["revision"], "b" * 64)
        definition = next(row for row in mcp.TOOL_DEFINITIONS if row["name"] == "restore_edit_history")
        self.assertTrue(definition["annotations"]["destructiveHint"])
        self.assertFalse(definition["annotations"]["idempotentHint"])

    def test_project_copy_holds_the_project_worker_lock(self):
        def assert_locked(root, engine, project_id):
            self.assertTrue(engine.lock_held)
            raise RuntimeError("copy attempted while project lock is held")

        with patch.object(mcp.studio_tools, "duplicate_project", side_effect=assert_locked):
            with self.assertRaisesRegex(RuntimeError, "lock is held"):
                self.server.call_tool("create_project_version", {
                    "project_id": PROJECT_ID, "confirm": True,
                })
        self.assertFalse(self.engine.lock_held)

    def test_create_project_version_requires_confirmation(self):
        with self.assertRaisesRegex(ValueError, "confirm=true"):
            self.server.call_tool("create_project_version", {"project_id": PROJECT_ID})
    
    def test_protocol_initialize_and_tools_list(self):
        initialized = mcp.handle_message(self.server, {
            "jsonrpc": "2.0", "id": 1, "method": "initialize",
            "params": {"protocolVersion": "2025-03-26"},
        })
        self.assertEqual(initialized["result"]["protocolVersion"], "2025-03-26")
        listed = mcp.handle_message(self.server, {
            "jsonrpc": "2.0", "id": 2, "method": "tools/list",
        })
        names = {tool["name"] for tool in listed["result"]["tools"]}
        self.assertIn("get_timeline", names)
        self.assertIn("apply_candidate_edit", names)
        self.assertIn("preview_candidate_edit", names)
        self.assertIn("create_project_version", names)
        self.assertIn("get_edit_history", names)
        self.assertIn("restore_edit_history", names)

    def test_tool_call_returns_structured_content_and_notifications_are_silent(self):
        response = mcp.handle_message(self.server, {
            "jsonrpc": "2.0", "id": 3, "method": "tools/call",
            "params": {"name": "search_transcript",
                       "arguments": {"project_id": PROJECT_ID, "query": "Welcome"}},
        })
        self.assertEqual(response["result"]["structuredContent"]["count"], 1)
        notification = mcp.handle_message(self.server, {
            "jsonrpc": "2.0", "method": "notifications/initialized",
        })
        self.assertIsNone(notification)

    def test_stdio_emits_protocol_only_and_flushes_responses(self):
        incoming = (
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"}) + "\n"
            + json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
        )
        output = io.StringIO()
        mcp.serve_stdio(self.server, stdin=io.StringIO(incoming), stdout=output)
        lines = output.getvalue().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["result"], {})


if __name__ == "__main__":
    unittest.main()
