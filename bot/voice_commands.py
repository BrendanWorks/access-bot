import logging
from typing import Optional

logger = logging.getLogger(__name__)


class VoiceCommandParser:
    """Parses voice transcripts into structured commands."""

    def __init__(self):
        self.stop_triggers = {"stop", "cancel", "abort", "halt", "never mind", "wait"}
        self.deliver_triggers = {
            "bring it to me",
            "bring it back",
            "bring it here",
            "come to me",
            "come here",
            "come back",
            "deliver it",
            "fetch it back",
        }
        self.retry_triggers = {
            "try again",
            "retry",
            "do it again",
            "one more time",
            "again",
        }
        self.status_triggers = {
            "what are you doing",
            "what's happening",
            "status",
            "what did you find",
            "what happened",
            "are you done",
        }
        self.search_triggers = {
            "find",
            "get",
            "grab",
            "pick up",
            "search for",
            "where is",
            "locate",
            "fetch",
            "retrieve",
            "bring me",
        }
        self.filler_words = {"my", "the", "a", "an", "please"}

    def parse(self, transcript: str) -> dict:
        """Parse a transcript into intent and object_query."""
        raw = transcript.strip().rstrip(".,!?")
        text = raw.lower()

        # Check stop (order 1)
        if any(trigger in text for trigger in self.stop_triggers):
            return {"intent": "stop", "object_query": None, "raw": raw}

        # Check deliver (order 2)
        if any(trigger in text for trigger in self.deliver_triggers):
            return {"intent": "deliver", "object_query": None, "raw": raw}

        # Check retry (order 3)
        if any(trigger in text for trigger in self.retry_triggers):
            return {"intent": "retry", "object_query": None, "raw": raw}

        # Check status (order 4)
        if any(trigger in text for trigger in self.status_triggers):
            return {"intent": "status", "object_query": None, "raw": raw}

        # Check search (order 5)
        for trigger in self.search_triggers:
            if trigger in text:
                # Extract text after trigger
                idx = text.find(trigger)
                after_trigger = text[idx + len(trigger) :].strip()

                # Strip multi-word fillers first
                after_trigger = after_trigger.replace("can you", " ").replace(
                    "could you", " "
                ).strip()

                # Split and filter single-word fillers
                words = after_trigger.split()
                filtered = [w for w in words if w not in self.filler_words]
                object_query = " ".join(filtered) if filtered else None

                if object_query:
                    object_query = object_query.strip().rstrip(".,!?;")

                if object_query:
                    return {
                        "intent": "search",
                        "object_query": object_query,
                        "raw": raw,
                    }
                else:
                    return {"intent": "unknown", "object_query": None, "raw": raw}

        # Unknown (order 6)
        return {"intent": "unknown", "object_query": None, "raw": raw}


class VoiceCommandListener:
    """Records and transcribes audio using faster-whisper."""

    def __init__(
        self,
        model_size="tiny",
        device="cpu",
        sample_rate=16000,
        chunk_duration_seconds=4,
        input_device_index=None,
    ):
        self.model_size = model_size
        self.device = device
        self.sample_rate = sample_rate
        self.chunk_duration_seconds = chunk_duration_seconds
        self.input_device_index = input_device_index
        self.parser = VoiceCommandParser()

        try:
            from faster_whisper import WhisperModel

            self.model = WhisperModel(self.model_size, device=self.device)
        except ImportError:
            raise ImportError(
                "faster-whisper not installed. Run: pip install faster-whisper"
            )

    def list_input_devices(self):
        """Print available audio input devices."""
        try:
            import sounddevice as sd

            devices = sd.query_devices()
            print("\nAvailable input devices:")
            for i, device in enumerate(devices):
                if device["max_input_channels"] > 0:
                    print(f"  {i}: {device['name']}")
            print()
        except ImportError:
            print("sounddevice not installed. Run: pip install sounddevice")

    def listen_once(self) -> dict:
        """Record one chunk, transcribe, and parse."""
        try:
            import sounddevice as sd
            import numpy as np
        except ImportError:
            raise ImportError(
                "sounddevice or numpy not installed. Run: pip install sounddevice numpy"
            )

        # Record audio chunk
        chunk_samples = self.sample_rate * self.chunk_duration_seconds
        audio = sd.rec(
            chunk_samples,
            samplerate=self.sample_rate,
            channels=1,
            device=self.input_device_index,
        )
        sd.wait()
        audio = audio.squeeze().astype(np.float32)

        # Transcribe with faster-whisper
        segments, info = self.model.transcribe(audio, language="en")
        transcript = "".join([segment.text for segment in segments]).strip()
        logger.debug(f"Raw transcript: {transcript}")

        # Parse and return
        result = self.parser.parse(transcript)
        return result

    def listen_loop(self, callback):
        """Loop recording and parsing until callback returns False."""
        try:
            while True:
                result = self.listen_once()
                should_continue = callback(result)
                if should_continue is False:
                    break
        except KeyboardInterrupt:
            pass
