import unittest
import numpy as np
from listen import clips
from speaker import fbank


class FakeMic:
    def __init__(self, levels):
        self.levels = iter(levels)

    def read(self, n):
        return np.full((n, 1), next(self.levels), dtype=np.float32), False


class TestAudio(unittest.TestCase):
    def test_short_command_dispatches_after_280ms_of_silence(self):
        mic = FakeMic([.0003] * 12 + [.08] * 25 + [.0003] * 14)
        audio = next(clips(mic))
        self.assertGreaterEqual(len(audio), 8000)

    def test_enrollment_preserves_longer_pause(self):
        mic = FakeMic([.08] * 42 + [.0003] * 16 + [.09] * 40 + [.0003] * 30)
        self.assertGreater(len(next(clips(mic, enroll=True))), 16000 * 1.7)

    def test_noise_and_two_utterances(self):
        gap = [.0003] * 48
        mic = FakeMic(gap + [.12] * 2 + gap + [.08] * 95 + gap + [.07] * 80 + gap)
        stream = clips(mic)
        for amplitude in [.08, .07]:
            audio = next(stream)
            self.assertAlmostEqual(float(audio.max()), amplitude)
            features = fbank(audio)
            self.assertEqual(features.shape[1], 80)
            self.assertTrue(np.isfinite(features).all())


if __name__ == "__main__":
    unittest.main()
