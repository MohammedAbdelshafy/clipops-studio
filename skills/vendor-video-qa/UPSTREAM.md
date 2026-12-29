Source: https://github.com/iamaanahmad/agents-video-editing-skills/tree/981466bde5d5044d08cb5af391770bfd16f9c4e4/skills/video-qa

The upstream skill and its only bundled script were inspected before use. The script uses the Python standard library and invokes `ffprobe` without a shell; it contains no direct networking. ClipOps restricts FFmpeg protocols to local files/pipes, corrects the invocation path and the upstream claim that faststart is checked, and preserves the MIT license in this directory. Do not run upstream installers as part of this skill.
