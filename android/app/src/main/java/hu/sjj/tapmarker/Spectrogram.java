package hu.sjj.tapmarker;

/** Log-frequency magnitude spectrogram of the song's samples (pure computation, no Android) and its palette. */
final class Spectrogram {
    private Spectrogram() {
    }

    static final int ROWS = 128;            // log-frequency rows of the spectrogram
    static final int FFT_N = 1024;
    static final double F_LO = 130;
    static final double F_HI = 5000;
    static final double RANGE_DB = 55;
    static final int[] PAL = new int[256];

    static {
        for (int i = 0; i < 256; i++) {
            float t = i / 255f;
            int r = (int) (255 * Math.min(1f, t * 1.6f));
            int g = (int) (255 * Math.max(0f, Math.min(1f, (t - 0.45f) * 2.2f)));
            int b = (int) (255 * Math.min(1f, t * 3f) * Math.min(1f, (1f - t) * 3f));
            PAL[i] = 0xFF000000 | (r << 16) | (g << 8) | b;
        }
    }

    static class Spec {
        byte[] data;        // frames x ROWS, row 0 = lowest frequency
        int frames;
        double hopSec;
        double offsetSec;   // time of frame 0 (window centre)
    }

    /** Log-frequency magnitude spectrogram (10 ms hop), values 0..255 over RANGE_DB below the maximum. */
    static Spec spectrogram(short[] x, int sr) {
        int n = FFT_N;
        int hop = Math.max(1, sr / 100);
        Spec sp = new Spec();
        sp.hopSec = hop / (double) sr;
        sp.offsetSec = n / 2.0 / sr;
        sp.frames = x.length >= n ? (x.length - n) / hop + 1 : 0;
        float[] win = new float[n];
        int[] rev = new int[n];
        float[] cos = new float[n / 2];
        float[] sin = new float[n / 2];
        int bits = Integer.numberOfTrailingZeros(n);
        for (int i = 0; i < n; i++) {
            win[i] = (float) (0.5 - 0.5 * Math.cos(2 * Math.PI * i / n));
            rev[i] = Integer.reverse(i) >>> (32 - bits);
        }
        for (int i = 0; i < n / 2; i++) {
            cos[i] = (float) Math.cos(2 * Math.PI * i / n);
            sin[i] = (float) Math.sin(2 * Math.PI * i / n);
        }
        double binHz = sr / (double) n;
        double ratio = F_HI / F_LO;
        int[] lo = new int[ROWS];
        int[] hi = new int[ROWS];
        double[] centre = new double[ROWS];
        float[] tilt = new float[ROWS];
        for (int r = 0; r < ROWS; r++) {
            double f0 = F_LO * Math.pow(ratio, (r - 0.5) / (ROWS - 1));
            double f1 = F_LO * Math.pow(ratio, (r + 0.5) / (ROWS - 1));
            double fc = F_LO * Math.pow(ratio, r / (double) (ROWS - 1));
            centre[r] = fc / binHz;
            lo[r] = (int) Math.ceil(f0 / binHz);
            hi[r] = Math.min(n / 2 - 2, (int) Math.floor(f1 / binHz));
            tilt[r] = (float) (3.0 * Math.log(fc / F_LO) / Math.log(2));
        }
        float[] db = new float[sp.frames * ROWS];
        float[] re = new float[n];
        float[] im = new float[n];
        float[] pw = new float[n / 2];
        float max = -1e9f;
        for (int f = 0; f < sp.frames; f++) {
            int base = f * hop;
            for (int i = 0; i < n; i++) {
                re[i] = x[base + i] * win[i] / 32768f;
                im[i] = 0;
            }
            fft(re, im, rev, cos, sin);
            for (int k = 0; k < n / 2; k++) {
                pw[k] = re[k] * re[k] + im[k] * im[k];
            }
            for (int r = 0; r < ROWS; r++) {
                float v = (float) (10 * Math.log10(rowPower(pw, lo[r], hi[r], centre[r]) + 1e-10)) + tilt[r];
                db[f * ROWS + r] = v;
                if (v > max) {
                    max = v;
                }
            }
        }
        sp.data = new byte[db.length];
        for (int i = 0; i < db.length; i++) {
            double v = Math.max(0, Math.min(1, (db[i] - (max - RANGE_DB)) / RANGE_DB));
            sp.data[i] = (byte) Math.round(255 * Math.pow(v, 1.6));
        }
        return sp;
    }

    /** Power of one spectrogram row: the maximum over its bins, or an interpolation when it spans less than a bin. */
    private static float rowPower(float[] pw, int lo, int hi, double centre) {
        if (hi > lo) {
            float p = 0;
            for (int k = lo; k <= hi; k++) {
                p = Math.max(p, pw[k]);
            }
            return p;
        }
        // a row spans ~2.9 % of its frequency, so hi <= lo (not clamped) only happens below bin ~69, far below n / 2:
        // k0 + 1 needs no clamp (a clamped hi <= lo puts the centre past bin 516, where pw[k0] is out of range anyway)
        int k0 = (int) Math.floor(centre);
        int k1 = k0 + 1;
        float fr = (float) (centre - k0);
        return pw[k0] * (1 - fr) + pw[k1] * fr;
    }

    static void fft(float[] re, float[] im, int[] rev, float[] cos, float[] sin) {
        int n = re.length;
        for (int i = 0; i < n; i++) {
            int j = rev[i];
            if (j > i) {
                float t = re[i];
                re[i] = re[j];
                re[j] = t;
                t = im[i];
                im[i] = im[j];
                im[j] = t;
            }
        }
        for (int len = 2; len <= n; len <<= 1) {
            int half = len >> 1;
            int step = n / len;
            for (int i = 0; i < n; i += len) {
                for (int k = 0; k < half; k++) {
                    float wr = cos[k * step];
                    float wi = -sin[k * step];
                    int a = i + k;
                    int b = a + half;
                    float tr = re[b] * wr - im[b] * wi;
                    float ti = re[b] * wi + im[b] * wr;
                    re[b] = re[a] - tr;
                    im[b] = im[a] - ti;
                    re[a] += tr;
                    im[a] += ti;
                }
            }
        }
    }
}
