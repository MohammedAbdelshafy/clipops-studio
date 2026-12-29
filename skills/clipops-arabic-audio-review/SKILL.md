---
name: clipops-arabic-audio-review
description: Review Egyptian Arabic captions, uncertain words, speech intelligibility and loudness on the local ClipOps pipeline.
---
# ClipOps Arabic captions and audio review

1. Compare each Arabic cue with its source audio, including names, numbers, code switching, dialect, silence hallucinations and clipped words. A model confidence or a generated transcript is not proof of accuracy.
2. Preserve logical text order and verify actual shaped output in a right-to-left capable renderer, including punctuation, mixed Arabic/Latin runs and highlight animation. Inspect still frames and playback at the final resolution.
3. Require a named human to resolve each flagged cue before approving the affected clip. Bind review to exact text and timing; edits require a new review. Do not silently turn uncertainty into an approved caption.
4. Listen to speech before and after cleanup; avoid noise reduction that damages consonants. Check music ducking and fades over cuts, then measure integrated loudness and true peak on the finished mix.
5. Record source, settings, measurements and unresolved issues; caption and audio quality remain unverified when suitable audio or a bilingual reviewer is unavailable.
