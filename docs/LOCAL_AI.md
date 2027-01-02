# ClipOps Local AI

## Selected local model

Default: **Qwen3.5-4B** through Ollama (`qwen3.5:4b`).

- Hugging Face: https://huggingface.co/Qwen/Qwen3.5-4B
- Ollama: https://ollama.com/library/qwen3.5:4b
- The Hugging Face model card describes a 4B vision-language model with native 262,144-token context and Apache-2.0 license.
- Ollama lists the 4B quantized artifact at approximately 3.3–4.0 GB, within the 30 GB ceiling.
- This is the practical default for the connected secondary Windows test host (16 GB RAM, integrated graphics). Larger models are not the default for that class of hardware.

Install the same model independently on Moe's Mac. Do not copy Ollama's model directory between computers.

## Windows

The editor's current Windows launcher starts ClipOps inside WSL2. The model must be installed inside that same Linux distribution so the editor can reach Ollama using Linux loopback:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools\install-local-ai-wsl.ps1
```

This wrapper calls `tools/install-local-ai-wsl.sh` inside the default WSL distribution. It installs Ollama there, binds to `127.0.0.1:11434`, pulls the 4B model and checks the 30 GiB file-size cap. It does not open an Ollama listener to the Windows LAN.

For other native Windows applications that run outside WSL, install a separate native Ollama copy with:

```powershell
powershell -ExecutionPolicy Bypass -File .\tools/install-local-ai.ps1
```

The native-Windows and WSL Ollama installations have separate model stores and use separate disk space. Install only the runtime you intend to use.

## macOS

After one-time ClipOps setup:

```bash
bash tools/install-local-ai-macos.sh
```

The installer uses the local Ollama service on 127.0.0.1:11434, checks the installed model size against 30 GB and does not configure a public listener, hosted provider or API key. Requests set a short 30-second idle lifetime so low-RAM desktops can reclaim memory after a creative-assist call.

## Studio workflows

Open a project and select **Tools → Local AI status** to check Ollama connectivity and model readiness. Use **Tools → AI creative assistant** for three hooks, three titles and source-anchored visual-beat suggestions.

The current assistant sends only the selected clip's bounded timed transcript text to the local model. It does not transmit source video, audio, face imagery or the project folder. Every response is a proposal; it does not change cuts, captions, project metadata, render approvals or posts.

Visual-beat opening phrases are checked against the transcript. This is a source-text check, not a factuality guarantee. A human still checks claims, names, quotations, language, visual feasibility and context.

## Hosted models

The default remains local. A hosted provider must be separately enabled with an explicit endpoint and data-handling review. A free price does not imply confidential-data eligibility. OpenRouter's NVIDIA Nemotron 3.5 Super VL free endpoint explicitly warns against sending confidential information and personal data such as voices or faces; ClipOps must not send customer footage, face images or recordings to that endpoint.

OpenRouter free variants are rate-limited. ClipOps has no paid fallback, automatic credit purchase or paid model routing enabled.