# Gemini Live input and reasoning, ElevenLabs output

This hybrid keeps the microphone PCM stream connected directly to Gemini Live. Neither
OpenAI transcription nor ElevenLabs Scribe is used in this path. Gemini's output
transcript is converted into short ElevenLabs TTS requests; its native audio is discarded
and never scheduled for playback. The selected ElevenLabs voice ID is resolved on the
server, including existing per-language overrides.

The live model understands microphone audio and handles the conversation. The EZO tool
still runs the backend model routes for research/documents/memory: set
`EZO_PREFERRED_PROVIDER=gemini` to prefer Gemini there too. Existing backend route fallback
policy remains in effect; selecting an output voice does not change those task models.

Native-audio Gemini models still generate audio internally to produce that transcript.
Discarding the audio does not eliminate its Google usage/cost. This implementation does
not claim a text-only native-audio session. It uses the supported output-transcription
channel instead of sending an unsupported response modality to a native-audio model.

## Vercel / API server environment

Set these in the **backend/API deployment**, for the environment you actually use:

```dotenv
EZO_REALTIME_PROVIDER=gemini
EZO_REALTIME_OUTPUT_VOICE=elevenlabs
EZO_PREFERRED_PROVIDER=gemini
GEMINI_API_KEY=<server-only Gemini key>
ELEVENLABS_API_KEY=<server-only ElevenLabs key>
EZO_ELEVENLABS_VOICE_ID=<chosen TTS voice ID>
# Optional Uzbek override; when present it takes precedence over the general voice ID:
EZO_ELEVENLABS_VOICE_ID_UZ=<chosen Uzbek TTS voice ID>
EZO_ELEVENLABS_TTS_MODEL_UZ=eleven_v4
EZO_ELEVENLABS_TTS_LANGUAGES=uz,en,ru
EZO_VOICE_PROVIDERS=elevenlabs
```

Do not paste placeholders as actual secrets. `EZO_ELEVENLABS_AGENT_ID` is an ElevenLabs
Conversational AI agent, **not** a TTS voice. The hybrid does not need that agent ID. A
voice ID only selects the voice identity; the chosen TTS model must also support Uzbek
and be accessible to the key/account. Existing `EZO_REALTIME_GEMINI_MODEL` configuration
and server model discovery are retained. No model name is changed just to select a voice.

Redeploy after changing Vercel environment variables. If API and UI are separate
projects, setting a variable only in the UI project cannot configure the Python backend.
Keep Live Talk enabled in the voice stage. For Uzbek testing, select Uzbek rather than
Auto to reduce language ambiguity. Language hints are not an accuracy guarantee.

`auto` output chooses this hybrid when Gemini and ElevenLabs keys plus a general/Uzbek
TTS voice are configured. `native` explicitly retains native provider audio. Explicit
hybrid selection restricts realtime providers to Gemini; it does not silently switch
recognition to an ElevenLabs agent/OpenAI or speech output to Gemini if a provider fails.
Missing TTS configuration is reported before creating the live connection.

## Latency and interruption

- A completed phrase is sent to TTS before the whole Gemini answer finishes.
- Long unpunctuated text is flushed in bounded pieces rather than waiting indefinitely.
- ElevenLabs generation for the next phrase can proceed while the previous audio plays.
- All requests pass through the existing voice concurrency/daily budget and HTTP rate
  limits. Each phrase is a separate TTS call; budget and billing must account for this.
- Interruption aborts pending TTS and stops scheduled audio. Late audio is ignored.
- Missing output transcription or a TTS error is visible and ends the live session; it never swaps in another voice.

There is an extra TTS network/generation/decode step. Sentence buffering reduces waiting
but cannot promise native speech-to-speech latency. Faster ElevenLabs models can be
selected through existing per-language model settings only after verifying Uzbek support
and account availability. Do not blindly select an English-only fast model.

## Verification

Controlled tests cover Gemini microphone/setup retention, early phrase synthesis,
Gemini PCM suppression, exclusive ElevenLabs output, aborting late audio, per-answer
budgets, authentication and missing configuration. No live keys or real microphone
recordings were used to claim production speech quality or latency.

Before release on the actual phone:

1. Start Live Talk with Uzbek selected and confirm “Gemini Live → ElevenLabs”.
2. Say: “Mening ismim Umidjon. Xatirchida ertaga ob-havo qanday?” Check the heard text.
3. Ask several questions; confirm all audio uses the same configured voice ID.
4. Interrupt mid-reply; the old answer must stop and must not resume afterwards.
5. Disable the ElevenLabs key in a test deployment; the app must report an error and
   must not play Gemini/OpenAI/browser speech as a substitute.
6. Measure time from end of user speech to first audible ElevenLabs audio. Test local
   questions and web-research questions separately: retrieval adds its own latency.

Official sources:
- [Gemini Live audio transcriptions](https://ai.google.dev/gemini-api/docs/live-guide)
- [Google AudioTranscriptionConfig](https://googleapis.github.io/js-genai/release_docs/interfaces/types.AudioTranscriptionConfig.html)
- [ElevenLabs TTS voice ID / model / language parameters](https://elevenlabs.io/docs/api-reference/text-to-speech/convert)
- [ElevenLabs models and supported languages](https://elevenlabs.io/docs/overview/models)
