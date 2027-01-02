#!/usr/bin/env python3
"""Single-user ClipOps review desk. All requests and media stay on loopback."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from http.cookies import SimpleCookie, CookieError
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import tempfile
import threading
import time
from urllib.parse import parse_qs, urlsplit

from studio_uploads import UploadStore, UploadError, TUS, EMPTY_RECEIPT, expires, checksum
from free_fallbacks import free_routes
import clipops_creative_review as creative_review
import clipops_skill_checks
import clipops_scene_review
import pilot_caption_review
import studio_delivery
import clipops_history
import clipops_studio_tools as studio_tools

LOG = logging.getLogger('clipops.studio')
from studio_preview import cloud_shell_origin, tailnet_origin, tailnet_login, devtunnel_origin

ASSETS = Path(__file__).resolve().parent / 'studio'
STATIC = {'/': ('index.html', 'text/html; charset=utf-8'), '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
          '/studio.css': ('studio.css', 'text/css; charset=utf-8'), '/Inter-latin.woff2': ('Inter-latin.woff2', 'font/woff2')}
LEGACY_MEDIA = 6 * 1024**3
MAX_JSON = 16 * 1024**2
ID = r'[0-9a-f]{32}'
CLIP = r'c[0-9]{2,4}'
MEDIA_TYPES = {'.mp4': 'video/mp4', '.mov': 'video/quicktime', '.mkv': 'video/x-matroska', '.webm': 'video/webm',
               '.srt': 'application/x-subrip', '.vtt': 'text/vtt; charset=utf-8'}
VIDEO_TYPES = {key: value for key, value in MEDIA_TYPES.items() if key not in ('.srt', '.vtt')}
PUBLIC_FIELDS = ('id', 'name', 'status', 'stage', 'progress', 'style', 'platform', 'audience', 'resolution', 'framing',
                 'brand', 'cleanup', 'push_in', 'speaker_positions', 'candidate_count', 'rendered_count',
                 'approved_count', 'created_at', 'updated_at', 'error', 'proxy_ready', 'edits', 'encoder')
CLIP_FIELDS = ('id', 'start', 'end', 'score', 'rationale', 'title', 'description', 'cta', 'preview', 'review', 'editor',
               'rendered', 'render_error', 'selection_edited', 'remove_ranges', 'punch_ins')


class RequestError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def project_view(project, detail):
    result = {k: project[k] for k in PUBLIC_FIELDS if k in project}
    src = project.get('source', {})
    result['source'] = {k: src[k] for k in ('name', 'duration', 'dimensions') if k in src}
    if detail:
        result['segments'] = project.get('segments', [])
        # Unknown-confidence cues require an explicit individual review. The
        # server computes these keys from the stored transcript and evidence;
        # clients cannot grant review by sending a boolean on an edited cue.
        result['caption_review_pending'] = (pilot_caption_review.pending(
            result['segments'], [(0, src['duration'])], project.get('caption_reviews', []),
            (project.get('transcription') or {}).get('method')) if result['segments'] else [])
        clips = []
        for source in project.get('candidates', []):
            clip = {k: source[k] for k in CLIP_FIELDS if k in source}
            quality = source.get('qc') or {}
            clip['qc'] = {k: quality[k] for k in ('passed', 'checks', 'manual_review', 'dimensions') if k in quality} or None
            rendering = source.get('render') or {}
            clip['render'] = {k: rendering[k] for k in ('duration', 'framing', 'framing_reason', 'dimensions',
                                                        'upscaled', 'encoder', 'encoder_requested',
                                                        'encoder_probes', 'retained_source_ranges', 'warnings') if k in rendering}
            clips.append(clip)
        result['candidates'] = clips
    return result


class DeskServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, root, engine, model=None, source_dir=None, cloud_shell=False, web_host=None, tailnet_host=None, tailnet_user=None, devtunnel_url=None):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.engine = engine
        self.model = Path(model).expanduser().resolve(strict=True) if model else None
        self.source_dir = Path(source_dir).expanduser().resolve(strict=True) if source_dir else None
        if self.source_dir and not self.source_dir.is_dir():
            raise ValueError("The source folder must be a local directory")
        self.upload_store = UploadStore(self.root)
        self.uploads = threading.BoundedSemaphore(1)
        self.slots = threading.BoundedSemaphore(6)
        self.visual_slots = threading.BoundedSemaphore(1)
        self.tool_slots = threading.BoundedSemaphore(1)
        self.lock = threading.RLock()
        self.active = set()
        self.mutating_tools = set()
        self.worker_errors = {}
        self.session = secrets.token_urlsafe(32)
        self.csrf = secrets.token_urlsafe(32)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='clipops-render')
        super().__init__(('127.0.0.1', port), DeskHandler)
        self.hosts = {f'127.0.0.1:{self.server_port}', f'localhost:{self.server_port}'}
        try:
            if sum((bool(cloud_shell), bool(tailnet_host or tailnet_user), bool(devtunnel_url))) > 1:
                raise ValueError('Choose exactly one private preview mode')
            if bool(tailnet_host) != bool(tailnet_user):
                raise ValueError('Tailscale private mode requires both host and owner login')
            self.tailnet_user = tailnet_login(tailnet_user) if tailnet_host else None
            self.dev_tunnel = bool(devtunnel_url)
            self.preview_origin = (cloud_shell_origin(self.server_port, web_host if web_host is not None else os.environ.get('WEB_HOST', ''))
                                   if cloud_shell else tailnet_origin(tailnet_host) if tailnet_host else
                                   devtunnel_origin(devtunnel_url) if self.dev_tunnel else None)
        except ValueError:
            self.server_close()
            raise
        self.dev_pair_code = secrets.token_urlsafe(24) if self.dev_tunnel else None
        self.dev_pair_deadline = time.monotonic() + 1200 if self.dev_tunnel else 0
        self.dev_pair_attempts = 0
        self.dev_pair_lock = threading.Lock()
        self.preview_host = urlsplit(self.preview_origin).netloc if self.preview_origin else None
        if self.preview_host:
            self.hosts.add(self.preview_host)
        self.cookie_name = f'clipops_{self.server_port}'

    def queue_job(self, project_id, count, clip_ids=None, proxy=False):
        with self.lock:
            if project_id in self.active or project_id in self.mutating_tools:
                raise RequestError(409, 'This project already has a job running.')
            if not self.slots.acquire(blocking=False):
                raise RequestError(429, 'The render queue is full. Try again after a job finishes.')
            self.worker_errors.pop(project_id, None)
            self.active.add(project_id)
            self.executor.submit(self._process, project_id, count, clip_ids, proxy)

    def _process(self, project_id, count, clip_ids, proxy):
        try:
            if proxy:
                self.engine.generate_proxy(self.root, project_id)
            else:
                self.engine.process_project(self.root, project_id, render_count=count, clip_ids=clip_ids, model=self.model)
        except Exception as exc:
            with self.lock:
                self.worker_errors[project_id] = self.safe_message(exc)
        finally:
            with self.lock:
                self.active.discard(project_id)
                self.slots.release()

    def safe_message(self, exc):
        message = str(exc).splitlines()[0][:320] if str(exc).strip() else 'The operation failed.'
        for private_path in (self.root, self.model, self.source_dir):
            if private_path:
                message = message.replace(str(private_path), '[local storage]')
        return message

    def details(self, project_id):
        project = project_view(self.engine.get_project(self.root, project_id), True)
        with self.lock:
            project['busy'] = project_id in self.active
            if project_id in self.worker_errors:
                project['error'] = self.worker_errors[project_id]
        project['eta'] = studio_tools.eta_for_project(project)
        project['export_history'] = studio_tools.ExportHistory(self.root).list(project_id)
        project['archived'] = project_id in studio_tools.ArchiveStore(self.root).archived_ids()
        return project

    def server_close(self):
        super().server_close()
        self.executor.shutdown(wait=True)


class DeskHandler(BaseHTTPRequestHandler):
    server: DeskServer
    server_version = 'ClipOps'
    sys_version = ''

    def setup(self):
        super().setup()
        self.connection.settimeout(45)

    def log_message(self, format, *args):
        # Request URLs can identify customer projects. The UI reports job errors.
        pass

    def _headers(self, status, mime, length, extra=()):
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(length))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Cross-Origin-Resource-Policy', 'same-origin')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        for name, value in extra:
            self.send_header(name, value)
        self.end_headers()

    def _json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self._headers(status, 'application/json; charset=utf-8', len(body))
        if self.command != 'HEAD':
            self.wfile.write(body)

    def _devtunnel_has_session(self):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except CookieError:
            return False
        token = cookie.get(self.server.cookie_name)
        return bool(token and secrets.compare_digest(token.value, self.server.session))

    def _devtunnel_pair(self):
        """One-use pairing; Microsoft account gate alone is not sufficient.

        Requires private Dev Tunnel, exact Origin, 32-char random code and
        an eight-attempt limit. No credentials or pairing codes in responses.
        """
        server = self.server
        hosts = self.headers.get_all('Host', [])
        if not server.dev_tunnel or self.command != 'POST':
            raise RequestError(404, 'This pairing route is unavailable.')
        if len(hosts) != 1 or hosts[0] not in server.hosts:
            raise RequestError(403, 'Unknown Studio host.')
        if self.headers.get('Sec-Fetch-Site') == 'cross-site':
            raise RequestError(403, 'Pairing must originate from Studio.')
        origin = self.headers.get('Origin')
        if origin != server.preview_origin:
            raise RequestError(403, 'Pair only on the exact private Studio HTTPS origin.')
        if self.headers.get_content_type() != 'application/x-www-form-urlencoded':
            raise RequestError(415, 'Use the local pairing form.')
        raw = self.rfile.read(self._length(128)).decode('ascii', 'replace')
        fields = parse_qs(raw, keep_blank_values=True, strict_parsing=True)
        if sorted(fields) != ['code'] or len(fields['code']) != 1:
            raise RequestError(400, 'Provide one pairing code.')
        code = fields['code'][0]
        if not isinstance(code, str) or len(code) != 32:
            raise RequestError(400, 'Invalid pairing code format.')
        with server.dev_pair_lock:
            if (server.dev_pair_code is None or time.monotonic() > server.dev_pair_deadline
                    or server.dev_pair_attempts >= 8):
                raise RequestError(429, 'Pairing unavailable. Restart ClipOps to generate a new code.')
            if not secrets.compare_digest(code, server.dev_pair_code):
                server.dev_pair_attempts += 1
                raise RequestError(403, 'Pairing code incorrect.')
            server.dev_pair_code = None
        self._headers(303, 'text/plain', 0, [
            ('Location', '/'),
            ('Set-Cookie', f'{server.cookie_name}={server.session}; HttpOnly; Secure; SameSite=Strict; Path=/')
        ])

    def _validate_request(self, path):
        hosts = self.headers.get_all('Host', [])
        if len(hosts) != 1 or hosts[0] not in self.server.hosts:
            raise RequestError(403, 'Use the local Studio address shown at startup.')
        if self.server.dev_tunnel and not self._devtunnel_has_session():
            if path == '/' and self.command in ('GET', 'HEAD'):
                return
            raise RequestError(403, 'Pair this private Dev Tunnel with the code shown on your laptop.')

        if self.server.tailnet_user:
            # Tailscale Serve removes spoofed identity headers before forwarding.
            # Gate even static GET / so a shared tailnet URL cannot grant a cookie.
            identities = self.headers.get_all('Tailscale-User-Login', [])
            if len(identities) != 1 or not secrets.compare_digest(
                    identities[0].lower(), self.server.tailnet_user):
                raise RequestError(403, 'Private ClipOps session belongs to a different tailnet user.')
        if self.headers.get('Sec-Fetch-Site') == 'cross-site' and not (path == '/' and self.command == 'GET'):
            raise RequestError(403, 'This route is available only inside Studio.')
        if path in STATIC and self.command in ('GET', 'HEAD'):
            return
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get('Cookie', ''))
        except CookieError:
            pass
        token = cookie.get(self.server.cookie_name)
        if not token or not secrets.compare_digest(token.value, self.server.session):
            raise RequestError(403, 'Open Studio in a local browser to begin a session.')
        if self.command in ('POST', 'PATCH', 'DELETE'):
            # Cloud Shell's account-authenticated HTTPS proxy may keep the
            # original Host or forward localhost. Accept only its exact
            # WEB_HOST-derived origin and retain the existing CSRF token.
            origins = {'http://' + hosts[0]}
            if self.server.preview_origin:
                if hosts[0] == self.server.preview_host:
                    origins = {self.server.preview_origin}
                else:
                    origins.add(self.server.preview_origin)
            if self.headers.get('Origin') not in origins or not secrets.compare_digest(self.headers.get('X-ClipOps-CSRF', ''), self.server.csrf):
                raise RequestError(403, 'This request requires an active Studio session. Reload the page.')

    def _length(self, maximum):
        raw = self.headers.get_all('Content-Length', [])
        if self.headers.get('Transfer-Encoding') or len(raw) != 1 or not re.fullmatch(r'[0-9]{1,14}', raw[0]):
            raise RequestError(411, 'A single byte length is required.')
        length = int(raw[0])
        if length < 1 or length > maximum:
            raise RequestError(413, 'The request exceeds the local size limit or is empty.')
        return length

    def _read_json(self):
        if self.headers.get_content_type() != 'application/json':
            raise RequestError(415, 'This action requires JSON.')
        value = json.loads(self.rfile.read(self._length(MAX_JSON)))
        if not isinstance(value, dict):
            raise RequestError(400, 'Expected a JSON object.')
        return value

    def _get(self, path):
        history_match = re.fullmatch(rf'/api/projects/({ID})/edit-history', path)
        if history_match:
            self._json(clipops_history.summary(self.server.root, history_match.group(1)))
            return
        if path == '/' and self.server.dev_tunnel and not self._devtunnel_has_session():
            page = ("""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Pair ClipOps Studio</title><style>body{font:16px system-ui;background:#0c1520;color:#edf8fa;max-width:32rem;margin:10vh auto;padding:2rem}input,button{font:inherit;padding:.8rem;width:100%;box-sizing:border-box;margin:.7rem 0}button{background:#b8f76f;border:0;border-radius:.7rem}input{background:#172739;color:white;border:1px solid #496078}</style></head><body><h1>ClipOps Studio · Private Pairing</h1><p>Sign in to your Microsoft or GitHub Dev Tunnel first. Enter the one-time code printed in your ClipOps laptop terminal. Never share it.</p><form action="/api/devtunnel/pair" method="post"><label for="code">One-time pairing code</label><input id="code" name="code" type="password" required minlength="32" maxlength="32" autocomplete="one-time-code"><button type="submit">Connect this browser</button></form></body></html>""").encode('utf-8')
            self._headers(200, 'text/html; charset=utf-8', len(page))
            if self.command != 'HEAD':
                self.wfile.write(page)
            return
        if path in STATIC:
            filename, mime = STATIC[path]
            content = (ASSETS / filename).read_bytes()
            extra = [('Set-Cookie', f'{self.server.cookie_name}={self.server.session}; HttpOnly; SameSite=Strict; Path=/' + ('; Secure' if self.server.preview_origin else ''))] if path == '/' and not self.server.dev_tunnel else []
            self._headers(200, mime, len(content), extra)
            if self.command != 'HEAD':
                self.wfile.write(content)
        elif path == '/api/session':
            self._json({'csrf': self.server.csrf, 'local_model': bool(self.server.model), 'upload_limit': self.server.upload_store.capacity, 'chunk_bytes': self.server.upload_store.chunk,
                        'local_sources': bool(self.server.source_dir)})
        elif path == '/api/fallbacks':
            self._json(free_routes(local_model=self.server.model is not None))
        elif path == '/api/local-sources' and self.server.source_dir:
            from itertools import islice

            files = (p.name for p in self.server.source_dir.iterdir()
                     if p.suffix.lower() in VIDEO_TYPES and not p.is_symlink() and p.is_file())
            self._json(sorted(islice(files, 200)))
        elif path == '/api/projects':
            archived = studio_tools.ArchiveStore(self.server.root).archived_ids()
            rows = []
            for item in self.server.engine.list_projects(self.server.root):
                row = project_view(item, False)
                row['archived'] = item['id'] in archived
                rows.append(row)
            self._json(rows)
        elif path == '/api/export-history':
            self._json(studio_tools.ExportHistory(self.server.root).list())
        elif match := re.fullmatch(rf'/api/projects/({ID})', path):
            self._json(self.server.details(match[1]))
        elif match := re.fullmatch(rf'/api/projects/({ID})/tool-files/(.+)', path):
            project_id, relative = match.groups()
            parts = relative.split('/')
            if (len(relative) > 240 or any(part in ('', '.', '..') for part in parts)
                    or any(chr(92) in part or ':' in part or any(ord(ch) < 32 for ch in part)
                           for part in parts)):
                raise RequestError(404, 'Tool artifact not found.')
            project_root = self.server.root / project_id
            raw_tool_root = project_root / '.clipops-tools'
            if project_root.is_symlink() or raw_tool_root.is_symlink():
                raise RequestError(404, 'Tool artifact not found.')
            tool_root = raw_tool_root.resolve()
            if not tool_root.is_relative_to(project_root.resolve()):
                raise RequestError(404, 'Tool artifact not found.')
            candidate = tool_root.joinpath(*parts)
            if candidate.is_symlink() or not candidate.is_file():
                raise RequestError(404, 'Tool artifact not found.')
            resolved = candidate.resolve()
            if not resolved.is_relative_to(tool_root):
                raise RequestError(404, 'Tool artifact not found.')
            self._file(resolved, 'tool-html' if resolved.suffix.lower() == '.html' else ('tool-image' if resolved.suffix.lower() in ('.jpg', '.jpeg', '.png') else 'tool'), resolved.name)
        elif match := re.fullmatch(rf'/api/projects/({ID})/({CLIP})/cuts', path):
            self._json(self.server.engine.suggest_cuts(self.server.root, match[1], match[2]))
        elif match := re.fullmatch(rf'/api/projects/({ID})/({CLIP})/visual', path):
            project = self.server.engine.get_project(self.server.root, match[1])
            clip = next((c for c in project.get('candidates', []) if c.get('id') == match[2]), None)
            if clip is None:
                raise RequestError(404, 'Candidate not found.')
            if not self.server.visual_slots.acquire(blocking=False):
                raise RequestError(429, 'Finish the current visual review before starting another scan.')
            try:
                source = self.server.engine.get_media_path(self.server.root, match[1], kind='source')
                result = clipops_scene_review.scene_review(source, clip['start'], clip['end'])
            finally:
                self.server.visual_slots.release()
            self._json({'candidate_id': match[2], **result})
        elif match := re.fullmatch(rf'/api/projects/({ID})/({CLIP})/creative', path):
            project = self.server.engine.get_project(self.server.root, match[1])
            clip = next((c for c in project.get('candidates', []) if c.get('id') == match[2]), None)
            if clip is None:
                raise RequestError(404, 'Candidate not found.')
            rows = creative_review.clean_segments(project.get('segments', []))
            creative_pack = creative_review.review_candidate(rows, clip)
            creative_pack['editorial_skill_review'] = clipops_skill_checks.review_skill_checks(
                rows, creative_pack, project.get('source', {}).get('duration'))
            self._json(creative_pack)
        elif match := re.fullmatch(rf'/api/projects/({ID})/approved-delivery.zip', path):
            if self.command != 'GET':
                raise RequestError(405, 'Approved ZIP downloads require GET.')
            with self.server.lock:
                if match[1] in self.server.active:
                    raise RequestError(409, 'Finish the running render before packaging deliveries.')
            with tempfile.TemporaryDirectory(prefix='.delivery-', dir=self.server.root) as temporary:
                archive = Path(temporary) / 'approved-clips.zip'
                studio_delivery.bundle_approved(self.server.engine, self.server.root, match[1], archive)
                project = self.server.engine.get_project(self.server.root, match[1])
                approved = [c['id'] for c in project.get('candidates', [])
                            if c.get('rendered') and c.get('review') == 'approved']
                studio_tools.ExportHistory(self.server.root).record(
                    project_id=match[1], project_name=project.get('name', ''),
                    preset=project.get('platform', 'reels'), profile='final',
                    clip_ids=approved, files=['approved-clips.zip'])
                self._file(archive, 'bundle', 'approved-clips')
        elif match := re.fullmatch(rf'/media/({ID})/(source|({CLIP})/(preview|webm|export|srt|vtt))', path):
            kind = match[4] or 'source'
            if kind == 'webm':
                file = self.server.engine.browser_preview(self.server.root, match[1], match[3])
            else:
                file = self.server.engine.get_media_path(self.server.root, match[1], clip_id=match[3], kind=kind)
            self._file(Path(file), kind, match[3])
        else:
            raise RequestError(404, 'Route not found.')

    def _file(self, path, kind, clip_id):
        # Open before sending success headers so a concurrent project deletion
        # produces an ordinary error response rather than a truncated 200/206.
        with path.open('rb') as media:
            size = os.fstat(media.fileno()).st_size
            start, end = 0, size - 1
            extra = [('Accept-Ranges', 'bytes')]
            status = 200
            if byte_range := self.headers.get('Range'):
                match = re.fullmatch(r'bytes=(\d{0,16})-(\d{0,16})', byte_range)
                if match and any(match.groups()):
                    first, last = match.groups()
                    start = int(first) if first else max(0, size - int(last))
                    end = min(int(last), size - 1) if first and last else size - 1
                if not match or not any(match.groups()) or start > end or start >= size:
                    self._headers(416, 'text/plain', 0, [('Content-Range', f'bytes */{size}')])
                    return
                status = 206
                extra.append(('Content-Range', f'bytes {start}-{end}/{size}'))
            if kind in ('export', 'srt', 'vtt', 'bundle', 'tool'):
                extra.append(('Content-Disposition', f'attachment; filename="{Path(str(clip_id)).name}"'))
            elif kind in ('tool-html', 'tool-image'):
                extra.append(('Content-Disposition', f'inline; filename="{Path(str(clip_id)).name}"'))
            tool_types = {'.zip': 'application/zip', '.ass': 'text/plain; charset=utf-8',
                          '.json': 'application/json; charset=utf-8', '.txt': 'text/plain; charset=utf-8',
                          '.html': 'text/html; charset=utf-8', '.jpg': 'image/jpeg',
                          '.jpeg': 'image/jpeg', '.png': 'image/png'}
            media_type = ('application/zip' if kind == 'bundle' else
                          tool_types.get(path.suffix.lower(), MEDIA_TYPES.get(path.suffix.lower(), 'application/octet-stream')))
            self._headers(status, media_type, max(0, end - start + 1), extra)
            if self.command == 'HEAD':
                return
            media.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                block = media.read(min(256 * 1024, remaining))
                if not block:
                    break
                self.wfile.write(block)
                remaining -= len(block)

    def _import_metadata(self, meta):
        if not isinstance(meta, dict) or meta.get('rights') is not True:
            raise RequestError(400, 'Confirm your rights to process the footage.')
        filename = meta.get('filename', '')
        if (not isinstance(filename, str) or not 1 <= len(filename) <= 180 or
                Path(filename).name != filename or '\\' in filename or any(ord(c) < 32 for c in filename)):
            raise RequestError(400, 'Invalid video filename.')
        suffix = Path(filename).suffix.lower()
        if suffix not in VIDEO_TYPES:
            raise RequestError(415, 'Choose an MP4, MOV, MKV or WebM source.')
        media_type = meta.get('mime') or 'application/octet-stream'
        compatible = {VIDEO_TYPES[suffix], 'application/octet-stream'}
        if suffix == '.mov':
            compatible.add('video/mp4')
        if media_type not in compatible:
            raise RequestError(415, 'The selected file type does not match its video extension.')
        transcript = meta.get('transcript')
        visual_only = meta.get('visual_only', False)
        if type(visual_only) is not bool:
            raise RequestError(400, 'Visual-only analysis must be true or false.')
        if visual_only and transcript is not None:
            raise RequestError(400, 'Choose either a transcript or visual-only analysis.')
        if transcript is None and self.server.model is None and not visual_only:
            raise RequestError(400, 'Choose a timestamped transcript or start Studio with --model.')
        if transcript is not None and not isinstance(transcript, (dict, list)):
            raise RequestError(400, 'Choose a timestamped JSON transcript.')
        count = meta.get('render_count', 5)
        if type(count) is not int or not 0 <= count <= 30:
            raise RequestError(400, 'Choose between zero and 30 initial renders.')
        name = meta.get('name') or Path(filename).stem
        if not isinstance(name, str) or not name.strip() or len(name) > 140:
            raise RequestError(400, 'Enter a project name of at most 140 characters.')
        return {'filename': filename, 'name': name.strip(), 'transcript': transcript, 'visual_only': visual_only,
                'render_count': count, 'style': meta.get('style', 'podcast'),
                'platform': meta.get('platform', 'shorts')}

    def _create_job(self, media, work, spec, **options):
        transcript = None
        if spec['transcript'] is not None:
            from pilot import save_json
            transcript = work / 'timed-transcript.json'
            save_json(transcript, spec['transcript'])
        return self.server.engine.create_project(media, self.server.root, transcript=transcript,
                model=None if spec.get('visual_only') else self.server.model, visual_only=spec.get('visual_only', False),
                rights=True, name=spec['name'], render_count=spec['render_count'],
                style=spec['style'], platform=spec['platform'], **options)

    def _import_result(self, project_id, count):
        try:
            self.server.queue_job(project_id, count)
        except (RequestError, UploadError) as exc:
            self._json({'id': project_id, 'message': str(exc)}, 201)
            return
        self._json({'id': project_id}, 201)

    def _upload_route(self, path):
        store = self.server.upload_store
        verb = self.command
        version = [('Tus-Resumable', TUS)]
        if path == '/api/uploads' and verb == 'POST':
            payload = self._read_json()
            spec = self._import_metadata(payload.get('metadata'))
            key = payload.get('id')
            if not isinstance(key, str):
                raise RequestError(400, 'Upload ID is required.')
            state = store.begin(key, payload.get('size'), spec)
            self._headers(201, 'text/plain', 0, version + [
                ('Location', '/api/uploads/' + key), ('Upload-Offset', str(state['offset'])),
                ('Upload-Expires', expires(state))])
            return
        match = re.fullmatch(rf'/api/uploads/({ID})(/complete)?', path)
        if not match:
            raise RequestError(404, 'Unknown upload route.')
        key, complete = match.groups()
        if complete and verb == 'POST':
            project, count = store.finish(key, self.server.root,
                                          lambda file, work, spec: self._create_job(
                                              file, work, spec, job_id=key, staged_upload=True))
            # A replay after completion returns the existing project without starting a new render.
            details = self.server.engine.get_project(self.server.root, project)
            if details['status'] == 'queued':
                self._import_result(project, count)
            else:
                self._json({'id': project}, 201)
            return
        if complete or verb not in ('HEAD', 'PATCH', 'DELETE'):
            raise RequestError(405, 'Use HEAD, PATCH or DELETE on the upload itself.')
        if self.headers.get('Tus-Resumable') != TUS:
            raise RequestError(412, 'Use Tus-Resumable 1.0.0 for upload requests.')
        status = 204
        if verb == 'DELETE':
            store.cancel(key)
            self._headers(status, 'text/plain', 0, version)
            return
        if verb == 'PATCH':
            if self.headers.get_content_type() != 'application/offset+octet-stream':
                raise RequestError(415, 'Use application/offset+octet-stream for chunks.')
            offsets = self.headers.get_all('Upload-Offset', [])
            hashes = self.headers.get_all('Upload-Checksum', [])
            if len(offsets) != 1 or not re.fullmatch(r'[0-9]{1,12}', offsets[0]) or len(hashes) != 1:
                raise RequestError(400, 'A byte offset and a checksum are required.')
            length = self._length(store.chunk)
            if not self.server.uploads.acquire(blocking=False):
                raise RequestError(429, 'Another upload is writing. Retry this chunk.')
            try:
                state = store.append(key, int(offsets[0]), length, checksum(hashes[0]), self.rfile)
            finally:
                self.server.uploads.release()
        else:
            status = 200
            state = store.inspect(key)
        self._headers(status, 'text/plain', 0, version + [
            ('Upload-Offset', str(state['offset'])), ('Upload-Length', str(state['size'])),
            ('Upload-Expires', expires(state)), ('Upload-Receipt', state.get('receipt', EMPTY_RECEIPT))])

    def _local_import(self):
        if not self.server.source_dir:
            raise RequestError(404, 'Configure a trusted local source folder first.')
        spec = self._import_metadata(self._read_json())
        media = self.server.source_dir / spec['filename']
        if media.is_symlink() or not media.is_file():
            raise RequestError(404, 'Choose a regular file in the configured source folder.')
        with tempfile.TemporaryDirectory(dir=self.server.root, prefix='.local-intake-') as scratch:
            job = self._create_job(media, Path(scratch), spec, reference=True)
        self._import_result(job, spec['render_count'])

    def _upload(self):
        if self.headers.get_content_type() != 'application/octet-stream':
            raise RequestError(415, 'Use the Studio import form to upload video.')
        length = self._length(LEGACY_MEDIA + MAX_JSON)
        header = self.headers.get('X-ClipOps-Metadata-Length', '')
        if not re.fullmatch(r'\d{1,8}', header) or not 1 <= int(header) < length or int(header) > MAX_JSON:
            raise RequestError(400, 'Invalid upload metadata length.')
        if length - int(header) > LEGACY_MEDIA:
            raise RequestError(413, 'Video exceeds the local size limit.')
        if not self.server.uploads.acquire(blocking=False):
            raise RequestError(429, 'Another import is in progress.')
        try:
            meta = self._import_metadata(json.loads(self.rfile.read(int(header))))
            filename, count = meta['filename'], meta['render_count']
            remaining = length - int(header)
            if shutil.disk_usage(self.server.root).free < 2 * remaining + 64 * 1024**2:
                raise RequestError(507, 'Local storage needs space for the upload and private project copy.')
            with tempfile.TemporaryDirectory(dir=self.server.root, prefix='.ingest-') as directory:
                tmp = Path(directory)
                # Create the transcript separately to avoid any name collision with the video.
                source = tmp / filename
                with source.open('xb') as out:
                    while remaining:
                        block = self.rfile.read(min(1024 * 1024, remaining))
                        if not block:
                            raise RequestError(400, 'The upload ended before the video was complete.')
                        out.write(block)
                        remaining -= len(block)
                transcript = None
                if meta.get('transcript') is not None:
                    transcript = tmp / 'timed-transcript.json'
                    transcript.write_text(json.dumps(meta['transcript'], ensure_ascii=False), encoding='utf-8')
                project_id = self.server.engine.create_project(source, self.server.root, transcript=transcript,
                    model=None if meta['visual_only'] else self.server.model, visual_only=meta['visual_only'],
                    rights=True, name=meta['name'], render_count=count, style=meta.get('style', 'podcast'), platform=meta.get('platform', 'shorts'))
            try:
                self.server.queue_job(project_id, count)
            except RequestError as exc:
                # The source is already safe. Keep a successfully imported job resumable.
                self._json({'id': project_id, 'message': str(exc)}, 201)
                return
            self._json({'id': project_id}, 201)
        finally:
            self.server.uploads.release()

    def _tool(self, tool, project_id=None):
        data = self._read_json()
        if set(data) - {'preset', 'profile', 'clip_id', 'topic', 'title', 'cues',
                        'count', 'min_seconds', 'max_seconds', 'duration',
                        'encoder', 'save', 'hashtags', 'headlines',
                        'text_color', 'background_color', 'delete_indexes',
                        'delete_ranges', 'focal_x', 'focal_y', 'caption_style',
                        'logo_corner', 'logo_w', 'logo_h', 'watermark',
                        'watermark_text', 'watermark_final', 'fetch',
                        'instruction', 'locale', 'metrics_csv'}:
            raise RequestError(400, 'Unknown tool option.')
        if 'instruction' in data and (not isinstance(data['instruction'], str)
                                      or len(data['instruction']) > 1000):
            raise RequestError(400, 'Instruction must be text up to 1000 characters.')
        if 'locale' in data and (not isinstance(data['locale'], str)
                                 or len(data['locale']) > 80):
            raise RequestError(400, 'Locale must be text up to 80 characters.')
        if 'metrics_csv' in data and (not isinstance(data['metrics_csv'], str)
                                      or len(data['metrics_csv']) > 200_000):
            raise RequestError(400, 'Metrics CSV must be text under 200 KB.')
        project = clip = media = None
        rendered = []
        mutating = bool(
            project_id and (tool in ('autosave', 'archive-restore') or (tool == 'templates' and data.get('save')))
        )
        if not self.server.tool_slots.acquire(blocking=False):
            raise RequestError(429, 'Another tool is running. Wait for it to finish.')
        try:
            if mutating:
                with self.server.lock:
                    if project_id in self.server.active or project_id in self.server.mutating_tools:
                        raise RequestError(409, 'Wait for the current job to finish before saving or restoring project state.')
                    self.server.mutating_tools.add(project_id)
            try:
                if project_id:
                    project = self.server.engine.get_project(self.server.root, project_id)
                    clip_id = data.pop('clip_id', None)
                    if clip_id:
                        clip = next((c for c in project.get('candidates', [])
                                     if c.get('id') == clip_id), None)
                        if clip is None:
                            raise RequestError(404, 'Candidate not found.')
                    if tool in ('audio-qc', 'thumbnails'):
                        kind = 'export' if clip and clip.get('rendered') else 'source'
                        media = self.server.engine.get_media_path(
                            self.server.root, project_id,
                            clip_id=clip['id'] if kind == 'export' else None, kind=kind)
                    elif tool in ('reframe', 'proxy-generate', 'render-cache', 'storyboard', 'beat-preview'):
                        media = self.server.engine.get_media_path(self.server.root, project_id, kind='source')
                    elif tool == 'approval-pack':
                        if not clip or not clip.get('rendered'):
                            raise RequestError(400, 'Render the selected candidate before creating its approval pack.')
                        media = self.server.engine.get_media_path(
                            self.server.root, project_id, clip_id=clip['id'], kind='export')
                    if tool == 'delivery-pack':
                        for c in project.get('candidates', []):
                            if c.get('rendered') and c.get('review') == 'approved':
                                rendered.append(self.server.engine.get_media_path(
                                    self.server.root, project_id, clip_id=c['id'], kind='export'))
                self._json(studio_tools.run_tool(
                    tool, project=project, clip=clip, options=data,
                    root=self.server.root, media_path=media, rendered_paths=rendered))
            finally:
                if mutating:
                    with self.server.lock:
                        self.server.mutating_tools.discard(project_id)
        finally:
            self.server.tool_slots.release()

    def _post(self, path):
        if match := re.fullmatch(r'/api/tools/([a-z-]+)', path):
            return self._tool(match[1])
        if match := re.fullmatch(rf'/api/projects/({ID})/tools/([a-z-]+)', path):
            return self._tool(match[2], match[1])
        if match := re.fullmatch(rf'/api/projects/({ID})/(duplicate|archive|re-export)', path):
            project_id, action = match.groups()
            data = self._read_json()
            with self.server.lock:
                if project_id in self.server.active:
                    raise RequestError(409, 'Wait for the current job to finish.')
                if action == 'duplicate':
                    return self._json(studio_tools.duplicate_project(
                        self.server.root, self.server.engine, project_id), 201)
                if action == 'archive':
                    archived = data.get('archived') is True
                    studio_tools.ArchiveStore(self.server.root).set_archived(project_id, archived)
                    return self._json({'ok': True, 'archived': archived})
                history = studio_tools.ExportHistory(self.server.root).list(project_id)
                entry = next((h for h in history if h['id'] == data.get('history_id')), None)
                if entry is None:
                    raise RequestError(404, 'Export history entry not found.')
                project = self.server.engine.get_project(self.server.root, project_id)
                ids = [i for i in entry['clip_ids']
                       if any(c['id'] == i for c in project.get('candidates', []))]
                if not ids:
                    raise RequestError(400, 'Those clips no longer exist in this project.')
                if entry.get('preset') and entry['preset'] != project.get('platform'):
                    self.server.engine.edit_project(
                        self.server.root, project_id, platform=entry['preset'])
                self.server.queue_job(project_id, len(ids), ids)
                return self._json({'ok': True, 'queued_clip_ids': ids,
                                   'preset': entry.get('preset'),
                                   'note': 'Re-export queued with stored settings; review before delivery.'}, 202)
        if path == '/api/import-local':
            self._local_import()
            return
        if path == '/api/import':
            self._upload()
            return
        history_match = re.fullmatch(rf'/api/projects/({ID})/edit-history/(undo|redo)', path)
        if history_match:
            project_id, direction = history_match.groups()
            data = self._read_json()
            if data.get('confirm') is not True or not isinstance(data.get('revision'), str):
                raise RequestError(400, 'Confirm the action and provide the current project revision.')
            with self.server.lock:
                if project_id in self.server.active:
                    raise RequestError(409, 'Wait for the current job to finish.')
            result = clipops_history.restore(
                self.server.root, project_id, direction, expected_revision=data['revision'])
            updated = result.pop('project')
            studio_tools.schedule_project_autosave(self.server.root, updated)
            self._json(result)
            return
        match = re.fullmatch(rf'/api/projects/({ID})/(edit|review|review-caption|render|proxy|purge|propose|search-moments)', path)
        if not match:
            raise RequestError(404, 'Route not found.')
        project_id, action = match.groups()
        data = self._read_json()
        with self.server.lock:
            if project_id in self.server.active:
                raise RequestError(409, 'Wait for the current job to finish.')
            engine, root = self.server.engine, self.server.root
            if action == 'search-moments':
                if set(data) != {'query'}:
                    raise RequestError(400, 'Provide a single topic or source quote.')
                project = engine.get_project(root, project_id)
                matches = creative_review.find_moments(project.get('segments', []), data['query'])
                return self._json({'query': data['query'], 'method': 'offline_transcript_tokens', 'matches': matches})
            if action == 'propose':
                if set(data) != {'candidate_id', 'instruction'} or not re.fullmatch(CLIP, str(data['candidate_id'])):
                    raise RequestError(400, 'Provide one candidate ID and supported edit instructions.')
                project = engine.get_project(root, project_id)
                clip = next((c for c in project.get('candidates', []) if c.get('id') == data['candidate_id']), None)
                if clip is None:
                    raise RequestError(404, 'Candidate not found.')
                return self._json(creative_review.propose_edit(clip, data['instruction'], project['source']['duration']))
            if action == 'edit':
                allowed = {'segments', 'style', 'platform', 'brand', 'resolution', 'framing', 'candidate_id', 'title',
                           'editor', 'start', 'end', 'description', 'cta', 'remove_ranges', 'cleanup', 'push_in',
                           'speaker_positions', 'audience', 'punch_ins', 'encoder', 'expected_timing'}
                if not data or set(data) - allowed:
                    raise RequestError(400, 'Unknown or missing editable field.')
                engine.edit_project(root, project_id, **data)
                # Debounced 30-second recovery snapshot after every accepted edit.
                updated = engine.get_project(root, project_id)
                studio_tools.schedule_project_autosave(root, updated)
            elif action == 'review':
                if data.get('decision') not in ('assigned', 'approved', 'rejected') or not re.fullmatch(CLIP, str(data.get('clip_id', ''))):
                    raise RequestError(400, 'Choose a candidate and a valid review decision.')
                engine.review_clip(root, project_id, data['clip_id'], data['decision'], data.get('editor', ''), rights=data.get('rights') is True)
                updated = engine.get_project(root, project_id)
                studio_tools.schedule_project_autosave(root, updated)
            elif action == 'review-caption':
                if (set(data) != {'index', 'cue_key', 'reviewer'} or type(data['index']) is not int
                        or not isinstance(data['cue_key'], str) or not re.fullmatch(r'[0-9a-f]{64}', data['cue_key'])
                        or not isinstance(data['reviewer'], str)):
                    raise RequestError(400, 'Review one current caption with a named reviewer.')
                engine.review_caption(root, project_id, data['index'], data['cue_key'], data['reviewer'])
                updated = engine.get_project(root, project_id)
                studio_tools.schedule_project_autosave(root, updated)
            elif action == 'render':
                project = engine.get_project(root, project_id)
                count, ids = data.get('render_count', 5), data.get('clip_ids')
                if type(count) is not int or not 0 <= count <= 30:
                    raise RequestError(400, 'Choose between zero and 30 renders.')
                if ids is not None:
                    available = {c['id'] for c in project.get('candidates', [])}
                    if not isinstance(ids, list) or not ids or len(ids) > 30 or not all(isinstance(i, str) and i in available for i in ids):
                        raise RequestError(400, 'Choose candidates from this project.')
                    if len(set(ids)) != len(ids) or count != len(ids):
                        raise RequestError(400, 'Choose each candidate once.')
                self.server.queue_job(project_id, count, ids)
            elif action == 'proxy':
                engine.get_project(root, project_id)
                self.server.queue_job(project_id, 0, proxy=True)
            elif action == 'purge':
                project = engine.get_project(root, project_id)
                if data.get('confirm_name') != project['name']:
                    raise RequestError(400, 'Type the project name to confirm deletion.')
                studio_tools.cancel_project_autosave(root, project_id)
                engine.purge_project(root, project_id)
                self.server.worker_errors.pop(project_id, None)
        self._json({'ok': True}, 202 if action in ('render', 'proxy') else 200)

    def _handle(self):
        try:
            path = urlsplit(self.path).path
            if path == '/api/devtunnel/pair' and self.server.dev_tunnel:
                self._devtunnel_pair()
                return
            self._validate_request(path)
            if path == '/api/uploads' or path.startswith('/api/uploads/'):
                self._upload_route(path)
            elif self.command == 'POST':
                self._post(path)
            elif self.command in ('PATCH', 'DELETE'):
                raise RequestError(405, 'This route does not support the request method.')
            else:
                self._get(path)
        except (ConnectionError, socket.timeout):
            # A client aborting a ranged media GET (WinError 10053) is not a server
            # fault; close quietly instead of reporting a storage outage.
            self.close_connection = True
        except (RequestError, UploadError) as exc:
            self._json(studio_tools.friendly_error(exc), exc.status)
        except FileNotFoundError:
            self._json(studio_tools.friendly_error(
                FileNotFoundError('This project or artifact is unavailable.')), 404)
        except PermissionError:
            self._json(studio_tools.friendly_error(PermissionError(
                'This artifact requires approval and a passing technical check.')), 403)
        except (ValueError, KeyError, TypeError) as exc:
            # Expected user/input errors: one-line log, no traceback noise
            # (and no transcript/project content in logs).
            LOG.warning('studio request rejected: %s',
                        self.server.safe_message(exc))
            self._json(studio_tools.friendly_error(
                ValueError(self.server.safe_message(exc))), 400)
        except RuntimeError as exc:
            LOG.exception('studio request failed')
            self._json(studio_tools.friendly_error(
                ValueError(self.server.safe_message(exc))), 400)
        except OSError:
            LOG.exception('studio storage failure')
            self._json(studio_tools.friendly_error(OSError(
                'Local storage is unavailable. Check disk space and project access.')), 500)

    do_GET = _handle
    do_HEAD = _handle
    do_POST = _handle
    do_PATCH = _handle
    do_DELETE = _handle


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path, help='Private local project directory')
    parser.add_argument('--port', default=8765, type=int)
    parser.add_argument('--source-dir', type=Path, help='Optional trusted folder for direct, read-only import')
    parser.add_argument('--open', action='store_true', help='Open the local studio in the default browser')
    parser.add_argument('--model', type=Path, help='Optional local faster-whisper model directory')
    parser.add_argument('--cloud-shell', action='store_true', help='Allow exact account-gated Google Cloud Shell HTTPS preview')
    parser.add_argument('--tailnet-host', help='Tailscale Serve private hostname: device.tailnet.ts.net')
    parser.add_argument('--tailnet-user', help='Tailscale owner login forwarded by Serve')
    parser.add_argument('--devtunnel-url', help='Microsoft Dev Tunnels private HTTPS host URL (no anonymous access)')
    args = parser.parse_args()
    import pilot
    os.umask(0o077)
    with DeskServer(args.port, args.root, pilot, model=args.model, source_dir=args.source_dir, cloud_shell=args.cloud_shell,
                    tailnet_host=args.tailnet_host, tailnet_user=args.tailnet_user,
                    devtunnel_url=args.devtunnel_url) as server:
        print(f'ClipOps Studio is ready at http://127.0.0.1:{server.server_port}', flush=True)
        if server.preview_origin:
            print(f'Private Studio HTTPS URL: {server.preview_origin}', flush=True)
            if server.tailnet_user:
                print('Require Tailscale Serve owner identity; never use public Funnel.', flush=True)
            if server.dev_tunnel:
                print('Microsoft/GitHub SIGN-IN REQUIRED (never --allow-anonymous).', flush=True)
                print(f'ClipOps one-time pairing code (20 min): {server.dev_pair_code}', flush=True)
                print('Use this code ONLY inside the authorized Dev Tunnel page. Never post it in chat.', flush=True)
        if args.open:
            import webbrowser
            opener = threading.Thread(target=webbrowser.open, args=(f'http://127.0.0.1:{server.server_port}',), daemon=True)
            opener.start()
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == '__main__':
    main()
