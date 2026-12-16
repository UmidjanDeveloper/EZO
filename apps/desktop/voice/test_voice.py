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
