# Live Talk: conversation continuity, memory and optional voice matching

## What changed

Every newly issued live provider token is now bound to one server-owned conversation.
OpenAI, Gemini and ElevenLabs session starts accept an existing conversation ID; the
server validates ownership and returns its bound ID. Both the `ezo` tool and transcript
reports resolve that binding even when the client omits an ID. A different supplied ID
is rejected; changing topics does not start a new chat. Starting a new chat deliberately
requires a new live session.

Tools and transcript saves share a client queue. Save failures are visible in the voice
stage instead of silently disappearing. Consent controls in Live Talk settings make
cross-chat memory opt-in. Deleting a chat removes its transcript, not the separately
consented memories: remove those on the Memory page.

Explicit introductions (`Mening ismim Umidjon`, `Меня зовут Умид`, `My name is …`)
produce high-importance profile memories without requiring a working extraction model
or embedding provider. Model extraction no longer discards deterministic facts when it
finds some other fact. Explicit name corrections update the automatic name and its
embedding. ElevenLabs receives the same consented EZO profile context as the other live
providers, via the SDK's contextual-update channel.

## Speaker matching is separate from remembering a name

An account name or transcript is not evidence of voice identity. Optional speaker
matching uses Resemblyzer's local CPU encoder. Only an explicitly consented embedding,
model identifier, display name and consent date are stored in that account's private
preferences. Normal user/preference API responses do not expose the embedding. Raw WAV
samples and unknown voices are never persisted. Delete the profile in Live Talk settings
or with `DELETE /api/voice/speaker`.

This is an **experimental similarity hint, not authentication, liveness detection or a
permission grant**. It supports one enrolled profile per signed-in account. It does not
identify arbitrary strangers or reliably separate simultaneous speakers. Short/noisy
speech returns uncertainty; it must not confidently label a person from insufficient
evidence. A recording or synthetic copy of a voice can fool it. Real-device and Uzbek
speech calibration is required before relying on its greetings.

When enrolled, initial provider context does not preload personal profile memories.
After enough input speech, the client compares a short in-memory microphone sample.
Recognized speech can trigger a natural name greeting; uncertain or unmatched speech
shows a notice and suppresses EZO personal-tool use and automatic memory capture for
that reported turn. This is an application guard, not a security boundary against a
modified authenticated client. API authorization still depends on the signed-in user.

## Enable locally

The bundled CPU encoder runs locally with NumPy. Model availability defaults to enabled.
An explicit EZO_SPEAKER_RECOGNITION=false keeps it disabled. Owner enrollment requires consent.
In meeting mode the operator must confirm participant consent. Guest vectors are held
only in the active browser session and discarded on exit. Speaker labels are estimates.
Review names before saving minutes. Use single-speaker turns of 3–16 seconds.
Do not use speaker matches to grant access or authorize actions.

## Optional PyTorch backend

The CPU path was smoke-tested in a separate Python 3.12 environment:

```bash
cd apps/api
uv pip install --python .venv/bin/python --torch-backend cpu -r requirements-speaker.txt
# In the server environment:
# EZO_SPEAKER_RECOGNITION=true
# EZO_SPEAKER_THRESHOLD=0.80
```

Restart the API after installation/configuration. A subsequent ordinary `uv sync`
can remove these optional packages; reinstall them or use an explicit image build.
The optional `speaker` Docker target includes the dependencies:

```bash
docker build --target speaker -t ezo-api:speaker apps/api
```

Select that image/target in your deployment's API service and allow adequate CPU/RAM for
PyTorch inference. The base Compose API has a 768 MiB limit, so explicitly raise its
memory budget (start testing at 2 GiB) for the optional speaker image and measure usage. The default production target is unchanged. The optional image target
has not been built in this task; validate it in the target deployment before release.

In Live Talk's settings, enable cross-chat memory if wanted. Enter your name and choose
“I consent to save my voice template — record”; speak alone for eight seconds, in a quiet
room. This stops an active call while enrolling. Start Live Talk again afterwards.
It needs at least roughly three seconds of usable input to attempt comparison. It does
not assume the previous speaker is still present when a new utterance has insufficient
audio. The microphone sample uses AudioWorklet, and assistant output periods are excluded.

`EZO_SPEAKER_THRESHOLD` defaults to 0.80 cosine similarity. Scores below threshold minus
0.15 are unmatched; the intervening band is uncertain. These are conservative starting
values, **not a calibrated probability or accuracy percentage**. Evaluate consented
same-person/different-person recordings across actual devices before changing them.

## Validation in this change

- Regression: multiple tool questions without a client conversation ID stay in one chat.
- Regression: a spoken name survives chat deletion and appears in a new ElevenLabs context.
- Consent revocation, unknown-speaker capture suppression, enrollment consent and deletion.
- Client tool/report queue; PCM16 WAV encoding; existing live-provider tests.
- Real CPU encoder loaded and processed three public Resemblyzer/LibriSpeech demo clips:
  two clips of speaker 1688 compared at 0.955 (recognized); speaker 1998 compared at
  0.669 (uncertain, not accepted as the enrolled voice). This tiny smoke test is not
  physical-device acceptance or an estimate of real-world accuracy.

Sources: [Resemblyzer](https://github.com/resemble-ai/Resemblyzer),
[upstream demo audio](https://github.com/resemble-ai/Resemblyzer/tree/master/audio_data),
[ElevenLabs JS SDK](https://elevenlabs.io/docs/agents-platform/libraries/java-script).
