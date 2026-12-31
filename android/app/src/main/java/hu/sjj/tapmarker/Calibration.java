package hu.sjj.tapmarker;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * The tap calibration computation: how late (or early) the user taps, measured on the calibration pieces.
 *
 * <p>The twin of {@code tools/sjjrs/calibration.py} with identical rules (see its module docstring for the
 * matching, the per-piece numbers, the overall offset with its bootstrap standard error and the beat fit); both
 * test suites check the shared vectors of {@code calibration/test_vectors.json}. Every computation follows the
 * Python code step by step (same summation order, same tie-breaking, the same SplitMix64 numbers), so the results
 * agree to the last bits. Times are seconds, deviations milliseconds (positive = the user taps late).
 *
 * <p>{@link #tapOffsetMs} is the delay the app subtracts from the taps of a song: the fit line at the
 * song's beat tightness score when the stored fit follows its pieces ({@link #fitResidualMs} at most
 * {@code FIT_MAX_RESID_MS}), otherwise the single offset of the output.
 */
final class Calibration {
    private static final String K_SE_MS = "se_ms";
    private static final String K_OFFSET_MS = "offset_ms";
    private static final String K_PIECES = "pieces";
    private Calibration() {
    }

    static final double SEARCH_S = 0.25;
    static final double KEEP_S = 0.10;
    static final int ITERATIONS = 3;
    static final double MIN_COVERAGE = 0.8;
    static final double MAX_MAD_MS = 40.0;
    static final double MAX_SE_MS = 5.0;
    static final int BOOT = 1000;
    static final long SEED = 20261108L;
    static final double FIT_MIN_MS = 15.0;
    static final double FIT_SE_K = 2.0;
    static final double FIT_MAX_RESID_MS = 10.0;   // the fit is used at tap time only this close to every valid piece

    /** SplitMix64 (Steele, Lea, Flood 2014); bit-identical with the Python class of the same name. */
    static final class Rng {
        long state;

        Rng(long seed) {
            state = seed;
        }

        long next() {
            state += 0x9E3779B97F4A7C15L;
            long z = state;
            z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
            z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
            return z ^ (z >>> 31);
        }

        int below(int n) {
            return (int) Long.remainderUnsigned(next(), n);
        }
    }

    /** One paired tap: indexes into the sorted taps and reference onsets, deviation tap - ref in seconds. */
    static final class Pair {
        final int tap;
        final int ref;
        final double dev;

        Pair(int tap, int ref, double dev) {
            this.tap = tap;
            this.ref = ref;
            this.dev = dev;
        }
    }

    static double median(double[] values) {
        double[] s = values.clone();
        Arrays.sort(s);
        int mid = s.length / 2;
        return s.length % 2 == 1 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
    }

    static double median(List<Double> values) {
        double[] a = new double[values.size()];
        for (int i = 0; i < a.length; i++) {
            a[i] = values.get(i);
        }
        return median(a);
    }

    /** Sample standard deviation (n - 1); 0 for fewer than two values. */
    static double sd(double[] values) {
        int n = values.length;
        if (n < 2) {
            return 0.0;
        }
        double sum = 0;
        for (double v : values) {
            sum += v;
        }
        double mean = sum / n;
        double sq = 0;
        for (double v : values) {
            sq += (v - mean) * (v - mean);
        }
        return Math.sqrt(sq / (n - 1));
    }

    /** Deviation of {@code t} from the nearest onset of the sorted, non-empty {@code ref}. */
    static double nearest(double t, double[] ref) {
        int lo = 0;
        int hi = ref.length;
        while (lo < hi) {
            int mid = (lo + hi) / 2;
            if (ref[mid] < t) {
                lo = mid + 1;
            } else {
                hi = mid;
            }
        }
        double best = Double.NaN;                   // stays NaN only for an empty ref
        for (int i = lo - 1; i <= lo; i++) {
            if (i >= 0 && i < ref.length) {
                double d = t - ref[i];
                if (Double.isNaN(best) || Math.abs(d) < Math.abs(best)) {
                    best = d;
                }
            }
        }
        return best;
    }

    static List<Pair> greedy(double[] taps, double[] ref, double shift) {
        List<double[]> cand = new ArrayList<>();
        for (int i = 0; i < taps.length; i++) {
            for (int j = 0; j < ref.length; j++) {
                double dist = Math.abs(taps[i] - ref[j] - shift);
                if (dist < KEEP_S) {
                    cand.add(new double[] {dist, i, j});
                }
            }
        }
        cand.sort((a, b) -> Double.compare(a[0], b[0]));   // stable: ties stay in (tap, ref) index order
        boolean[] usedT = new boolean[taps.length];
        boolean[] usedR = new boolean[ref.length];
        List<Pair> pairs = new ArrayList<>();
        for (double[] c : cand) {
            int i = (int) c[1];
            int j = (int) c[2];
            if (usedT[i] || usedR[j]) {
                continue;
            }
            usedT[i] = true;
            usedR[j] = true;
            pairs.add(new Pair(i, j, taps[i] - ref[j]));
        }
        pairs.sort((a, b) -> Integer.compare(a.tap, b.tap));
        return pairs;
    }

    static double[] sorted(double[] v) {
        double[] s = v.clone();
        Arrays.sort(s);
        return s;
    }

    /** The pairs of the sorted {@code taps} and {@code ref} (seconds). */
    static List<Pair> match(double[] taps, double[] ref) {
        taps = sorted(taps);
        ref = sorted(ref);
        List<Pair> none = new ArrayList<>();
        // an empty ref needs no check of its own: nearest() is NaN then, so no tap is near and `none` is returned
        List<Double> near = new ArrayList<>();
        for (double t : taps) {
            double d = nearest(t, ref);
            if (Math.abs(d) <= SEARCH_S) {
                near.add(d);
            }
        }
        if (near.isEmpty()) {
            return none;
        }
        double shift = median(near);
        List<Pair> pairs = none;
        for (int k = 0; k < ITERATIONS; k++) {
            pairs = greedy(taps, ref, shift);
            if (pairs.isEmpty()) {
                return none;
            }
            double[] d = new double[pairs.size()];
            for (int i = 0; i < d.length; i++) {
                d[i] = pairs.get(i).dev;
            }
            shift = median(d);
        }
        return pairs;
    }

    /** The numbers of one piece (null = no paired tap); {@code dev} is kept for {@link #overall}. */
    static final class Piece {
        int nRef;
        int nTaps;
        int nMatched;
        double coverage;
        Double median;
        Double mad;
        Double mean;
        Double sd;
        Double se;
        Double beat;
        boolean valid;
        double[] dev;

        JSONObject toJson() throws JSONException {
            JSONObject o = new JSONObject();
            o.put("n_ref", nRef);
            o.put("n_taps", nTaps);
            o.put("n_matched", nMatched);
            o.put("coverage", coverage);
            o.put("median_ms", orNull(median));
            o.put("mad_ms", orNull(mad));
            o.put("mean_ms", orNull(mean));
            o.put("sd_ms", orNull(sd));
            o.put("beat", orNull(beat));
            o.put("valid", valid);
            o.put(K_SE_MS, orNull(se));
            return o;
        }
    }

    static Object orNull(Object v) {
        return v == null ? JSONObject.NULL : v;
    }

    static Piece piece(double[] taps, double[] ref, Double beat) {
        List<Pair> pairs = match(taps, ref);
        Piece p = new Piece();
        p.dev = new double[pairs.size()];
        for (int i = 0; i < p.dev.length; i++) {
            p.dev[i] = pairs.get(i).dev * 1000.0;
        }
        p.nRef = ref.length;
        p.nTaps = taps.length;
        p.nMatched = p.dev.length;
        p.coverage = p.nRef > 0 ? (double) p.nMatched / p.nRef : 0.0;
        p.beat = beat;
        if (p.dev.length > 0) {
            double med = median(p.dev);
            double[] abs = new double[p.dev.length];
            double sum = 0;
            for (int i = 0; i < abs.length; i++) {
                abs[i] = Math.abs(p.dev[i] - med);
                sum += p.dev[i];
            }
            p.median = med;
            p.mad = median(abs);
            p.mean = sum / p.dev.length;
            p.sd = sd(p.dev);
        }
        p.valid = p.coverage >= MIN_COVERAGE && p.mad <= MAX_MAD_MS;
        return p;
    }

    static double[] bootMedians(List<double[]> groups, Rng rng) {
        int total = 0;
        for (double[] g : groups) {
            total += g.length;
        }
        double[] out = new double[BOOT];
        double[] pool = new double[total];
        for (int b = 0; b < BOOT; b++) {
            int k = 0;
            for (double[] g : groups) {
                for (int i = 0; i < g.length; i++) {
                    pool[k++] = g[rng.below(g.length)];
                }
            }
            out[b] = median(pool);
        }
        return out;
    }

    /** Least-squares line y = a + b * x as {a, b}; null when fewer than two distinct x. */
    static double[] linearFit(double[] xs, double[] ys) {
        int n = xs.length;
        double sx = 0;
        for (double x : xs) {
            sx += x;
        }
        double mx = sx / n;
        double sxx = 0;
        for (double x : xs) {
            sxx += (x - mx) * (x - mx);
        }
        if (sxx <= 0) {
            return null;
        }
        double sy = 0;
        for (double y : ys) {
            sy += y;
        }
        double my = sy / n;
        double sxy = 0;
        for (int i = 0; i < n; i++) {
            sxy += (xs[i] - mx) * (ys[i] - my);
        }
        double b = sxy / sxx;
        return new double[] {my - b * mx, b};
    }

    /** The beat fit of the valid pieces, or null when the softest and the snappiest one do not differ clearly. */
    static double[] beatFit(Map<String, Piece> pieces) {
        List<Piece> use = new ArrayList<>();
        for (Piece p : pieces.values()) {
            if (p.valid && p.beat != null) {
                use.add(p);
            }
        }
        if (use.size() < 2) {
            return null;
        }
        Piece soft = use.get(0);
        Piece snappy = use.get(0);
        for (Piece p : use) {
            if (p.beat < soft.beat) {
                soft = p;
            }
            if (p.beat > snappy.beat) {
                snappy = p;
            }
        }
        double diff = Math.abs(soft.median - snappy.median);
        double se = Math.sqrt(soft.se * soft.se + snappy.se * snappy.se);
        if (diff <= FIT_MIN_MS || diff <= FIT_SE_K * se) {
            return null;
        }
        double[] xs = new double[use.size()];
        double[] ys = new double[use.size()];
        for (int i = 0; i < xs.length; i++) {
            xs[i] = use.get(i).beat;
            ys[i] = use.get(i).median;
        }
        return linearFit(xs, ys);
    }

    /** The calibration result of all pieces (in play order). */
    static final class Result {
        Double offset;
        Double se;
        int nMatched;
        boolean ok;
        List<String> failing = new ArrayList<>();
        Map<String, Piece> pieces = new LinkedHashMap<>();
        double[] fit;

        JSONObject toJson() throws JSONException {
            JSONObject o = new JSONObject();
            o.put(K_OFFSET_MS, orNull(offset));
            o.put(K_SE_MS, orNull(se));
            o.put("n_matched", nMatched);
            o.put("ok", ok);
            o.put("failing", new JSONArray(failing));
            o.put(K_PIECES, piecesJson());
            o.put("fit", fitJson());
            return o;
        }

        JSONObject piecesJson() throws JSONException {
            JSONObject ps = new JSONObject();
            for (Map.Entry<String, Piece> e : pieces.entrySet()) {
                ps.put(e.getKey(), e.getValue().toJson());
            }
            return ps;
        }

        Object fitJson() throws JSONException {
            if (fit == null) {
                return JSONObject.NULL;
            }
            JSONObject f = new JSONObject();
            f.put("a", fit[0]);
            f.put("b", fit[1]);
            return f;
        }
    }

    static Result overall(Map<String, Piece> results) {
        Rng rng = new Rng(SEED);
        Result r = new Result();
        List<double[]> groups = new ArrayList<>();
        for (Map.Entry<String, Piece> e : results.entrySet()) {
            Piece p = e.getValue();
            if (p.dev.length > 0) {
                List<double[]> one = new ArrayList<>();
                one.add(p.dev);
                p.se = sd(bootMedians(one, rng));
            } else {
                p.se = null;
            }
            r.pieces.put(e.getKey(), p);
            if (p.valid) {
                groups.add(p.dev);
            } else {
                r.failing.add(e.getKey());
            }
        }
        if (!groups.isEmpty()) {
            List<Double> all = new ArrayList<>();
            for (double[] g : groups) {
                for (double d : g) {
                    all.add(d);
                }
            }
            r.nMatched = all.size();
            r.offset = median(all);
            r.se = sd(bootMedians(groups, rng));
        }
        r.ok = r.failing.isEmpty() && r.se != null && r.se <= MAX_SE_MS;
        r.fit = beatFit(r.pieces);
        return r;
    }

    /** The stored record of one output device (the value under its key in the shared store). */
    static JSONObject entry(Result r, String date, String appVersion, String device) throws JSONException {
        JSONObject o = new JSONObject();
        o.put(K_OFFSET_MS, orNull(r.offset));
        o.put(K_SE_MS, orNull(r.se));
        o.put(K_PIECES, r.piecesJson());
        o.put("fit", r.fitJson());
        o.put("date", date);
        o.put("app_version", appVersion);
        o.put("device", device);
        return o;
    }

    /** The largest |median - fit line| (ms) over the valid pieces with a beat score; null without fit or pieces. */
    static Double fitResidualMs(JSONObject entry) {
        JSONObject fit = entry.optJSONObject("fit");
        JSONObject pieces = entry.optJSONObject(K_PIECES);
        if (fit == null || pieces == null) {
            return null;
        }
        Double worst = null;
        JSONArray names = pieces.names();
        for (int i = 0; names != null && i < names.length(); i++) {
            JSONObject p = pieces.optJSONObject(names.optString(i));
            if (p == null || !p.optBoolean("valid") || p.isNull("beat")) {
                continue;
            }
            double line = fit.optDouble("a") + fit.optDouble("b") * p.optDouble("beat");
            double d = Math.abs(p.optDouble("median_ms") - line);
            worst = worst == null ? d : Math.max(worst, d);
        }
        return worst;
    }

    /**
     * The delay (ms, positive = the user taps late) subtracted from the taps of a song with beat tightness
     * {@code score} (null: unknown) on the output of the stored {@code entry} (null: no calibration, 0).
     */
    static double tapOffsetMs(JSONObject entry, Double score) {
        if (entry == null) {
            return 0;
        }
        Double resid = fitResidualMs(entry);
        if (score != null && resid != null && resid <= FIT_MAX_RESID_MS) {
            JSONObject fit = entry.optJSONObject("fit");
            return fit.optDouble("a") + fit.optDouble("b") * score;
        }
        return entry.isNull(K_OFFSET_MS) ? 0 : entry.optDouble(K_OFFSET_MS);
    }
}
