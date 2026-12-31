package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

/** The signal code of the app: FFT, spectrogram, palette, click tone and the small static helpers. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class SignalTest {
    static float[][] tables(int n) {
        float[] cos = new float[n / 2], sin = new float[n / 2];
        for (int i = 0; i < n / 2; i++) {
            cos[i] = (float) Math.cos(2 * Math.PI * i / n);
            sin[i] = (float) Math.sin(2 * Math.PI * i / n);
        }
        return new float[][]{cos, sin};
    }

    static int[] reverse(int n) {
        int[] rev = new int[n];
        int bits = Integer.numberOfTrailingZeros(n);
        for (int i = 0; i < n; i++) {
            rev[i] = Integer.reverse(i) >>> (32 - bits);
        }
        return rev;
    }

    @Test
    public void fftMatchesTheDirectTransform() {
        int n = 16;
        float[] re = new float[n], im = new float[n];
        java.util.Random r = new java.util.Random(5);
        double[] x = new double[n];
        for (int i = 0; i < n; i++) {
            x[i] = r.nextGaussian();
            re[i] = (float) x[i];
        }
        float[][] t = tables(n);
        Spectrogram.fft(re, im, reverse(n), t[0], t[1]);
        for (int k = 0; k < n; k++) {
            double sr = 0, si = 0;
            for (int i = 0; i < n; i++) {
                sr += x[i] * Math.cos(2 * Math.PI * i * k / n);
                si -= x[i] * Math.sin(2 * Math.PI * i * k / n);
            }
            assertEquals(sr, re[k], 1e-4);
            assertEquals(si, im[k], 1e-4);
        }
    }

    @Test
    public void fftOfAnImpulseIsFlat() {
        int n = 8;
        float[] re = new float[n], im = new float[n];
        re[0] = 1;
        float[][] t = tables(n);
        Spectrogram.fft(re, im, reverse(n), t[0], t[1]);
        for (int k = 0; k < n; k++) {
            assertEquals(1, re[k], 1e-6);
            assertEquals(0, im[k], 1e-6);
        }
    }

    @Test
    public void spectrogramShapeAndTiming() {
        short[] x = Fixtures.sine(1000, 1.0);
        Spectrogram.Spec sp = Spectrogram.spectrogram(x, Fixtures.SR);
        int hop = Fixtures.SR / 100;
        assertEquals((x.length - Spectrogram.FFT_N) / hop + 1, sp.frames);
        assertEquals(sp.frames * Spectrogram.ROWS, sp.data.length);
        assertEquals(hop / (double) Fixtures.SR, sp.hopSec, 1e-12);
        assertEquals(Spectrogram.FFT_N / 2.0 / Fixtures.SR, sp.offsetSec, 1e-12);
    }

    @Test
    public void spectrogramPeaksAtTheToneRow() {
        Spectrogram.Spec sp = Spectrogram.spectrogram(Fixtures.sine(1000, 1.0), Fixtures.SR);
        int mid = sp.frames / 2;
        int best = 0;
        for (int r = 0; r < Spectrogram.ROWS; r++) {
            if ((sp.data[mid * Spectrogram.ROWS + r] & 0xff) > (sp.data[mid * Spectrogram.ROWS + best] & 0xff)) {
                best = r;
            }
        }
        double expected = (Spectrogram.ROWS - 1) * Math.log(1000 / Spectrogram.F_LO)
                / Math.log(Spectrogram.F_HI / Spectrogram.F_LO);
        assertEquals(expected, best, 3);
        assertEquals(255, sp.data[mid * Spectrogram.ROWS + best] & 0xff, 40);
    }

    /** Straight double-precision port of the documented algorithm (naive DFT, no tables). */
    static byte[] referenceSpectrogram(short[] x, int sr, int frames) {
        int n = Spectrogram.FFT_N, rows = Spectrogram.ROWS, hop = Math.max(1, sr / 100);
        double binHz = sr / (double) n, ratio = Spectrogram.F_HI / Spectrogram.F_LO;
        double[] db = new double[frames * rows];
        double max = -1e9;
        for (int f = 0; f < frames; f++) {
            double[] pw = new double[n / 2];
            for (int k = 0; k < n / 2; k++) {
                double re = 0, im = 0;
                for (int i = 0; i < n; i++) {
                    double s = x[f * hop + i] * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / n)) / 32768.0;
                    re += s * Math.cos(2 * Math.PI * i * k / n);
                    im -= s * Math.sin(2 * Math.PI * i * k / n);
                }
                pw[k] = re * re + im * im;
            }
            for (int r = 0; r < rows; r++) {
                double f0 = Spectrogram.F_LO * Math.pow(ratio, (r - 0.5) / (rows - 1));
                double f1 = Spectrogram.F_LO * Math.pow(ratio, (r + 0.5) / (rows - 1));
                double fc = Spectrogram.F_LO * Math.pow(ratio, r / (double) (rows - 1));
                int lo = (int) Math.ceil(f0 / binHz);
                int hi = Math.min(n / 2 - 2, (int) Math.floor(f1 / binHz));
                double p;
                if (hi > lo) {
                    p = 0;
                    for (int k = lo; k <= hi; k++) {
                        p = Math.max(p, pw[k]);
                    }
                } else {
                    double c = fc / binHz;
                    int k0 = (int) Math.floor(c);
                    int k1 = Math.min(n / 2 - 1, k0 + 1);
                    p = pw[k0] * (1 - (c - k0)) + pw[k1] * (c - k0);
                }
                double v = 10 * Math.log10(p + 1e-10) + 3.0 * Math.log(fc / Spectrogram.F_LO) / Math.log(2);
                db[f * rows + r] = v;
                max = Math.max(max, v);
            }
        }
        byte[] out = new byte[db.length];
        for (int i = 0; i < db.length; i++) {
            double v = Math.max(0, Math.min(1, (db[i] - (max - Spectrogram.RANGE_DB)) / Spectrogram.RANGE_DB));
            out[i] = (byte) Math.round(255 * Math.pow(v, 1.6));
        }
        return out;
    }

    @Test
    public void spectrogramMatchesAnIndependentReference() {
        // 10100 Hz: the top rows reach past bin n/2-2 (clamped), low rows interpolate, middle rows take the maximum
        int sr = 10100, hop = sr / 100, n = Spectrogram.FFT_N;
        short[] x = new short[n + 3 * hop];
        java.util.Random rnd = new java.util.Random(7);
        double[] hz = {300, 1000, 2500, 5040};
        double[] amp = {6000, 9000, 5000, 7000};
        for (int i = 0; i < x.length; i++) {
            double s = rnd.nextGaussian() * 300;
            for (int j = 0; j < hz.length; j++) {
                s += amp[j] * Math.sin(2 * Math.PI * hz[j] * i / sr);
            }
            x[i] = (short) Math.round(s);
        }
        Spectrogram.Spec sp = Spectrogram.spectrogram(x, sr);
        assertEquals(4, sp.frames);
        byte[] ref = referenceSpectrogram(x, sr, 4);
        assertEquals(ref.length, sp.data.length);
        for (int i = 0; i < ref.length; i++) {
            assertEquals("cell " + i, ref[i] & 0xff, sp.data[i] & 0xff, 3);
        }
    }

    @Test
    public void spectrogramOfAVeryQuietSignalIsFlooredAt1eMinus10() {
        // two 1-LSB impulses n/2 apart: the odd bins are exactly empty, the even ones sit just above the 1e-10 power floor
        int sr = 10100, hop = sr / 100, n = Spectrogram.FFT_N;
        short[] x = new short[n + hop];
        x[n / 4] = 1;
        x[3 * n / 4] = 1;
        Spectrogram.Spec sp = Spectrogram.spectrogram(x, sr);
        assertEquals(2, sp.frames);
        byte[] ref = referenceSpectrogram(x, sr, 2);
        for (int i = 0; i < ref.length; i++) {
            assertEquals("cell " + i, ref[i] & 0xff, sp.data[i] & 0xff, 3);
        }
        int bright = 0;
        for (byte b : sp.data) {
            bright += (b & 0xff) > 0 ? 1 : 0;
        }
        assertTrue(bright > ref.length / 4);
    }

    @Test
    public void spectrogramOfSilenceReachesFullBrightnessAtTheTopRow() {
        // p = 0 everywhere: 10*log10(0 + 1e-10) stays finite, the row with the largest tilt is the maximum (255)
        Spectrogram.Spec sp = Spectrogram.spectrogram(new short[Fixtures.SR / 2], Fixtures.SR);
        assertEquals(255, sp.data[Spectrogram.ROWS - 1] & 0xff);
        assertTrue((sp.data[0] & 0xff) < 255);
    }

    @Test
    public void spectrogramOfExactlyOneWindowHasOneFrame() {
        Spectrogram.Spec sp = Spectrogram.spectrogram(new short[Spectrogram.FFT_N], Fixtures.SR);
        assertEquals(1, sp.frames);
        assertEquals(Spectrogram.ROWS, sp.data.length);
    }

    @Test
    public void spectrogramOfSilenceIsTheSameInEveryFrame() {
        Spectrogram.Spec sp = Spectrogram.spectrogram(new short[Fixtures.SR / 2], Fixtures.SR);
        assertTrue(sp.frames > 1);
        for (int r = 0; r < Spectrogram.ROWS; r++) {
            assertEquals(sp.data[r], sp.data[Spectrogram.ROWS + r]);
        }
    }

    @Test
    public void spectrogramOfAShortSignalHasNoFrames() {
        Spectrogram.Spec sp = Spectrogram.spectrogram(new short[100], Fixtures.SR);
        assertEquals(0, sp.frames);
        assertEquals(0, sp.data.length);
    }

    @Test
    public void spectrogramAt48kHz() {
        Spectrogram.Spec sp = Spectrogram.spectrogram(Fixtures.sine(440, 0.3), 48000);
        assertTrue(sp.frames > 0);
        assertEquals(480 / 48000.0, sp.hopSec, 1e-12);
    }

    @Test
    public void paletteGoesFromBlackToBright() {
        assertEquals(256, Spectrogram.PAL.length);
        assertEquals(0xFF000000, Spectrogram.PAL[0]);
        assertEquals(0xFF, Spectrogram.PAL[255] >>> 24);
        assertEquals(0xFF, (Spectrogram.PAL[255] >> 16) & 0xff);
        assertTrue(((Spectrogram.PAL[200] >> 8) & 0xff) > ((Spectrogram.PAL[100] >> 8) & 0xff));
    }

    @Test
    public void clickIsADecayingTone() {
        short[] c = Player.CLICK;
        assertEquals(1100, c.length);
        assertEquals(0, c[0]);
        int early = 0, late = 0;
        for (int i = 0; i < 200; i++) {
            early = Math.max(early, Math.abs(c[i]));
        }
        for (int i = 900; i < c.length; i++) {
            late = Math.max(late, Math.abs(c[i]));
        }
        assertTrue(early > 5000);
        assertTrue(late < early / 10);
    }

    @Test
    public void fmtShowsMinutesSecondsAndMilliseconds() {
        assertEquals("00:00.000", Marks.fmt(0));
        assertEquals("01:05.250", Marks.fmt(65.25));
        assertEquals("12:00.001", Marks.fmt(720.0006));
    }

    @Test
    public void tsecParsesHoursMinutesSeconds() {
        assertEquals(0, SongIndex.tsec("00:00:00.000"), 1e-9);
        assertEquals(83.5, SongIndex.tsec("00:01:23.500"), 1e-9);
        assertEquals(3723.25, SongIndex.tsec("01:02:03.250"), 1e-9);
    }
}
