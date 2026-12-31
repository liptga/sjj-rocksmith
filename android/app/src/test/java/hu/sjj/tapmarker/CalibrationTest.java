package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The calibration computation: the vectors shared with tests/test_calibration.py plus the edge cases. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CalibrationTest {
    static final double[] REF = {1.0, 1.6, 2.2, 2.8, 3.4, 4.0, 4.6, 5.2, 5.8, 6.4};

    /** calibration/test_vectors.json of the repository (the unit tests run in android/app). */
    static JSONObject vectors() throws Exception {
        File f = new File("../../calibration/test_vectors.json");
        if (!f.exists()) {
            f = new File("calibration/test_vectors.json");
        }
        return new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
    }

    static double[] doubles(JSONArray a) throws Exception {
        double[] out = new double[a.length()];
        for (int i = 0; i < out.length; i++) {
            out[i] = a.getDouble(i);
        }
        return out;
    }

    static void close(Object expected, Object got, double tol, String where) throws Exception {
        if (expected instanceof JSONObject) {
            JSONObject e = (JSONObject) expected;
            JSONObject g = (JSONObject) got;
            assertEquals(where + " keys", e.length(), g.length());
            for (Iterator<String> it = e.keys(); it.hasNext(); ) {
                String k = it.next();
                assertTrue(where + "." + k + " missing", g.has(k));
                close(e.get(k), g.get(k), tol, where + "." + k);
            }
        } else if (expected instanceof JSONArray) {
            JSONArray e = (JSONArray) expected;
            JSONArray g = (JSONArray) got;
            assertEquals(where + " length", e.length(), g.length());
            for (int i = 0; i < e.length(); i++) {
                close(e.get(i), g.get(i), tol, where + "[" + i + "]");
            }
        } else if (expected instanceof Number && got instanceof Number) {
            assertEquals(where, ((Number) expected).doubleValue(), ((Number) got).doubleValue(), tol);
        } else {
            assertEquals(where, expected, got);
        }
    }

    @Test
    public void sharedVectors() throws Exception {
        JSONObject doc = vectors();
        double tol = doc.getDouble("tolerance");
        JSONArray cases = doc.getJSONArray("cases");
        assertEquals(4, cases.length());
        for (int c = 0; c < cases.length(); c++) {
            JSONObject cs = cases.getJSONObject(c);
            String name = cs.getString("name");
            JSONArray pieces = cs.getJSONArray("pieces");
            Map<String, Calibration.Piece> results = new LinkedHashMap<>();
            for (int k = 0; k < pieces.length(); k++) {
                JSONObject p = pieces.getJSONObject(k);
                String stem = p.getString("stem");
                double[] taps = doubles(p.getJSONArray("taps"));
                double[] ref = doubles(p.getJSONArray("ref"));
                Double beat = p.isNull("beat") ? null : p.getDouble("beat");
                JSONArray pairs = new JSONArray();
                for (Calibration.Pair pr : Calibration.match(taps, ref)) {
                    pairs.put(new JSONArray().put(pr.tap).put(pr.ref));
                }
                close(cs.getJSONObject("pairs").getJSONArray(stem), pairs, 0, name + " pairs " + stem);
                results.put(stem, Calibration.piece(taps, ref, beat));
            }
            close(cs.getJSONObject("overall"), Calibration.overall(results).toJson(), tol, name);
        }
        JSONArray offsets = doc.getJSONArray("tap_offsets");
        assertEquals(10, offsets.length());
        for (int k = 0; k < offsets.length(); k++) {
            JSONObject o = offsets.getJSONObject(k);
            String name = o.getString("name");
            JSONObject entry = o.getJSONObject("entry");
            Double resid = Calibration.fitResidualMs(entry);
            close(o.get("residual_ms"), resid == null ? JSONObject.NULL : resid, tol, name + " residual");
            JSONArray at = o.getJSONArray("offsets");
            for (int i = 0; i < at.length(); i++) {
                JSONArray pair = at.getJSONArray(i);
                Double score = pair.isNull(0) ? null : pair.getDouble(0);
                assertEquals(name + " at " + score, pair.getDouble(1), Calibration.tapOffsetMs(entry, score), tol);
            }
        }
        assertEquals(0, Calibration.tapOffsetMs(null, 50.0), 0);
    }

    @Test
    public void splitMix64KnownValues() {
        Calibration.Rng rng = new Calibration.Rng(0);
        assertEquals(0xE220A8397B1DCDAFL, rng.next());
        assertEquals(0x6E789E6AA1B965F4L, rng.next());
        assertEquals(0x06C45D188009454FL, rng.next());
        Calibration.Rng r = new Calibration.Rng(1);
        for (int i = 0; i < 100; i++) {
            int k = r.below(7);
            assertTrue(k >= 0 && k < 7);
        }
    }

    @Test
    public void helpers() {
        assertEquals(2.5, Calibration.median(new double[] {4, 1, 2, 3}), 0);
        assertEquals(2.0, Calibration.median(new double[] {3, 1, 2}), 0);
        assertEquals(0.0, Calibration.sd(new double[] {5}), 0);
        assertEquals(Math.sqrt(2), Calibration.sd(new double[] {1, 3}), 1e-12);
        assertEquals(-1.0, Calibration.nearest(0.0, new double[] {1, 2}), 0);
        assertEquals(7.0, Calibration.nearest(9.0, new double[] {1, 2}), 0);
        assertNull(Calibration.linearFit(new double[] {1, 1}, new double[] {2, 3}));
        double[] f = Calibration.linearFit(new double[] {0, 1, 2}, new double[] {1, 3, 5});
        assertEquals(1.0, f[0], 1e-12);
        assertEquals(2.0, f[1], 1e-12);
    }

    @Test
    public void matchEdgeCases() {
        assertTrue(Calibration.match(new double[0], REF).isEmpty());
        assertTrue(Calibration.match(new double[] {1}, new double[0]).isEmpty());
        assertTrue(Calibration.match(new double[] {9}, new double[] {1, 2}).isEmpty());
        double[] taps = new double[REF.length];
        for (int i = 0; i < taps.length; i++) {
            taps[taps.length - 1 - i] = REF[i] + 0.2;
        }
        List<Calibration.Pair> pairs = Calibration.match(taps, REF);
        assertEquals(10, pairs.size());
        assertEquals(0.2, pairs.get(3).dev, 1e-12);
    }

    static Calibration.Piece piece(double offset, Double beat) {
        double[] jitter = {0, 0.004, -0.004, 0.002, -0.002};
        double[] ref = new double[40];
        double[] taps = new double[40];
        for (int i = 0; i < 40; i++) {
            ref[i] = 1.0 + 0.6 * i;
            taps[i] = ref[i] + offset + jitter[i % jitter.length];
        }
        return Calibration.piece(taps, ref, beat);
    }

    @Test
    public void overallAndFit() throws Exception {
        Map<String, Calibration.Piece> m = new LinkedHashMap<>();
        m.put("soft", piece(0.080, 0.0));
        m.put("mid", piece(0.060, 50.0));
        m.put("snappy", piece(0.040, 100.0));
        Calibration.Result r = Calibration.overall(m);
        assertTrue(r.ok);
        assertEquals(60, r.offset, 1);
        assertNotNull(r.fit);
        assertEquals(-0.4, r.fit[1], 0.02);
        JSONObject e = Calibration.entry(r, "2026-11-08T12:00:00", "1.0.3", "SM-S908B");
        assertEquals("SM-S908B", e.getString("device"));
        assertEquals(r.offset, e.getDouble("offset_ms"), 0);
        assertEquals(3, e.getJSONObject("pieces").length());
        assertEquals(-0.4, e.getJSONObject("fit").getDouble("b"), 0.02);

        Map<String, Calibration.Piece> same = new LinkedHashMap<>();
        same.put("a", piece(0.08, 50.0));
        same.put("b", piece(0.04, 50.0));
        same.put("c", piece(0.04, null));
        assertNull(Calibration.overall(same).fit);
        Map<String, Calibration.Piece> small = new LinkedHashMap<>();
        small.put("a", piece(0.058, 0.0));
        small.put("b", piece(0.050, 100.0));
        assertNull(Calibration.overall(small).fit);
    }

    @Test
    public void noisyDifferenceHasNoFit() {
        Calibration.Piece soft = piece(0.08, 0.0);
        Calibration.Piece snappy = piece(0.05, 100.0);
        soft.se = 12.0;
        snappy.se = 12.0;
        Map<String, Calibration.Piece> m = new LinkedHashMap<>();
        m.put("soft", soft);
        m.put("snappy", snappy);
        assertNull(Calibration.beatFit(m));
        soft.se = 3.0;
        snappy.se = 3.0;
        assertNotNull(Calibration.beatFit(m));
    }

    @Test
    public void nothingValid() throws Exception {
        Map<String, Calibration.Piece> m = new LinkedHashMap<>();
        m.put("none", Calibration.piece(new double[0], REF, null));
        Calibration.Result r = Calibration.overall(m);
        assertFalse(r.ok);
        assertNull(r.offset);
        assertTrue(r.toJson().isNull("offset_ms"));
        assertTrue(r.toJson().isNull("fit"));
        assertEquals("none", r.failing.get(0));
        assertFalse(Calibration.overall(new LinkedHashMap<>()).ok);
        assertEquals(0.0, Calibration.piece(new double[] {1}, new double[0], null).coverage, 0);
    }

    // ---- mutation step 207 ----

    @Test
    public void nearestKeepsTheEarlierOnATie() {
        assertEquals(0.5, Calibration.nearest(1.5, new double[] {1, 2}), 0);
        assertEquals(0.0, Calibration.nearest(2.0, new double[] {1, 2, 3}), 0);
    }

    @Test
    public void greedyPairing() {
        // exactly KEEP_S away is not kept
        assertTrue(Calibration.greedy(new double[] {0.1}, new double[] {0.0}, 0).isEmpty());
        assertEquals(1, Calibration.greedy(new double[] {0.09}, new double[] {0.0}, 0).size());
        // a tap is used once: the nearer reference wins
        List<Calibration.Pair> one = Calibration.greedy(new double[] {0.0}, new double[] {0.0, 0.05}, 0);
        assertEquals(1, one.size());
        assertEquals(0, one.get(0).ref);
        // the closest candidate goes first, whatever the index order
        List<Calibration.Pair> two = Calibration.greedy(new double[] {0.05, 0.0}, new double[] {0.0}, 0);
        assertEquals(1, two.size());
        assertEquals(1, two.get(0).tap);
    }

    @Test
    public void matchSortsItsInputsAndKeepsTheSearchBoundary() {
        double[] taps = new double[REF.length];
        double[] ref = new double[REF.length];
        for (int i = 0; i < taps.length; i++) {
            taps[taps.length - 1 - i] = REF[i] + 0.2;
            ref[ref.length - 1 - i] = REF[i];
        }
        List<Calibration.Pair> pairs = Calibration.match(taps, ref);
        assertEquals(10, pairs.size());
        for (int k = 0; k < pairs.size(); k++) {
            assertEquals(k, pairs.get(k).tap);
            assertEquals(k, pairs.get(k).ref);
        }
        // exactly SEARCH_S away still counts
        assertEquals(1, Calibration.match(new double[] {0.25}, new double[] {0.0}).size());
        // the median of the nearest deviations (0) is no tap's deviation: nothing paired
        assertTrue(Calibration.match(new double[] {0.24, 0.76}, new double[] {0.0, 1.0}).isEmpty());
    }

    @Test
    public void matchRunsThreeIterations() {
        double[] devs = {0.22, -0.24, -0.01, -0.18, -0.06, -0.13, 0.1, -0.19};
        double[] ref = new double[devs.length];
        double[] taps = new double[devs.length];
        for (int i = 0; i < devs.length; i++) {
            ref[i] = 10.0 * i;
            taps[i] = ref[i] + devs[i];
        }
        List<Calibration.Pair> pairs = Calibration.match(taps, ref);
        int[] expected = {1, 3, 4, 5, 7};
        assertEquals(expected.length, pairs.size());
        for (int k = 0; k < expected.length; k++) {
            assertEquals(expected[k], pairs.get(k).tap);
        }
    }

    @Test
    public void pieceValidityBoundaries() {
        double[] ref = new double[10];
        for (int i = 0; i < ref.length; i++) {
            ref[i] = 1.0 + i;
        }
        // coverage exactly MIN_COVERAGE is valid, one tap less is not
        assertTrue(Calibration.piece(java.util.Arrays.copyOf(ref, 8), ref, null).valid);
        assertFalse(Calibration.piece(java.util.Arrays.copyOf(ref, 7), ref, null).valid);
        // a MAD of exactly MAX_MAD_MS (devs -40, 0, +40 ms, exact in binary floating point) is valid
        double r1 = 0.1;
        Calibration.Piece edge = Calibration.piece(new double[] {0.04, r1 - 0.04, 5.0}, new double[] {0.0, r1, 5.0},
                null);
        assertEquals(3, edge.nMatched);
        assertEquals(Calibration.MAX_MAD_MS, edge.mad, 0);
        assertTrue(edge.valid);
        // a larger MAD makes a fully covered piece invalid
        Calibration.Piece wide = Calibration.piece(new double[] {1.0, 10.95, 20.9}, new double[] {1.0, 11.0, 21.0}, null);
        assertEquals(3, wide.nMatched);
        assertEquals(50.0, wide.mad, 1e-6);
        assertFalse(wide.valid);
    }

    static Calibration.Piece fake(Double beat, double median, double se) {
        Calibration.Piece p = new Calibration.Piece();
        p.valid = true;
        p.beat = beat;
        p.median = median;
        p.se = se;
        return p;
    }

    static Map<String, Calibration.Piece> pieces(Calibration.Piece... ps) {
        Map<String, Calibration.Piece> m = new LinkedHashMap<>();
        for (int i = 0; i < ps.length; i++) {
            m.put("p" + i, ps[i]);
        }
        return m;
    }

    @Test
    public void beatFitPicksTheFirstSoftestAndSnappiest() {
        // equal softest beats: the first one counts (80), not the later one (50)
        assertNotNull(Calibration.beatFit(pieces(fake(0.0, 80, 1), fake(0.0, 50, 1), fake(100.0, 40, 1))));
        // equal snappiest beats: the first one counts (40), not the later one (78)
        assertNotNull(Calibration.beatFit(pieces(fake(0.0, 80, 1), fake(100.0, 40, 1), fake(100.0, 78, 1))));
        // the snappiest is not the last piece
        assertNotNull(Calibration.beatFit(pieces(fake(100.0, 40, 1), fake(0.0, 80, 1), fake(50.0, 78, 1))));
        // all beats equal: no fit
        assertNull(Calibration.beatFit(pieces(fake(50.0, 80, 1), fake(50.0, 40, 1))));
    }

    @Test
    public void beatFitDifferenceBoundaries() {
        // a difference of exactly FIT_MIN_MS is not clear
        assertNull(Calibration.beatFit(pieces(fake(0.0, 80, 0), fake(100.0, 65, 0))));
        assertNotNull(Calibration.beatFit(pieces(fake(0.0, 80, 0), fake(100.0, 64, 0))));
        // a difference of exactly FIT_SE_K standard errors (se = sqrt(6^2 + 8^2) = 10) is not clear
        assertNull(Calibration.beatFit(pieces(fake(0.0, 80, 6), fake(100.0, 60, 8))));
        assertNotNull(Calibration.beatFit(pieces(fake(0.0, 80, 6), fake(100.0, 59, 8))));
    }

    @Test
    public void overallOkNeedsEveryPieceAndASmallError() {
        Map<String, Calibration.Piece> mixed = new LinkedHashMap<>();
        mixed.put("good", piece(0.06, null));
        mixed.put("bad", Calibration.piece(new double[0], REF, null));
        Calibration.Result r = Calibration.overall(mixed);
        assertNotNull(r.se);
        assertEquals(1, r.failing.size());
        assertFalse(r.ok);

        double[] jitter = {0, 0.03, -0.03, 0.02, -0.02};
        double[] ref = new double[10];
        double[] taps = new double[10];
        for (int i = 0; i < 10; i++) {
            ref[i] = 1.0 + 0.6 * i;
            taps[i] = ref[i] + jitter[i % jitter.length];
        }
        Map<String, Calibration.Piece> noisy = new LinkedHashMap<>();
        noisy.put("noisy", Calibration.piece(taps, ref, null));
        Calibration.Result n = Calibration.overall(noisy);
        assertTrue(n.failing.isEmpty());
        assertTrue(n.se > Calibration.MAX_SE_MS);
        assertFalse(n.ok);
    }

    @Test
    public void fitResidualSkipsPiecesWithoutAUsableBeat() throws Exception {
        JSONObject fit = new JSONObject().put("a", 100.0).put("b", -0.6);
        JSONObject ps = new JSONObject();
        ps.put("notAnObject", 5);
        ps.put("invalid", new JSONObject().put("valid", false).put("beat", 10.0).put("median_ms", 200.0));
        ps.put("nullBeat", new JSONObject().put("valid", true).put("beat", JSONObject.NULL).put("median_ms", 200.0));
        ps.put("noBeat", new JSONObject().put("valid", true).put("median_ms", 200.0));
        ps.put("ok", new JSONObject().put("valid", true).put("beat", 50.0).put("median_ms", 70.0));
        assertEquals(0.0, Calibration.fitResidualMs(new JSONObject().put("fit", fit).put("pieces", ps)), 1e-9);
        ps.put("far", new JSONObject().put("valid", true).put("beat", 0.0).put("median_ms", 107.0));
        assertEquals(7.0, Calibration.fitResidualMs(new JSONObject().put("fit", fit).put("pieces", ps)), 1e-9);
    }

    @Test
    public void fitResidualWithoutPiecesIsNull() throws Exception {
        JSONObject fit = new JSONObject().put("a", 1.0).put("b", 2.0);
        assertNull(Calibration.fitResidualMs(new JSONObject().put("fit", fit)));
        assertNull(Calibration.fitResidualMs(new JSONObject().put("fit", fit).put("pieces", new JSONObject())));
        assertNull(Calibration.fitResidualMs(new JSONObject().put("pieces", new JSONObject())));
    }

    @Test
    public void tapOffsetFitBoundaryAndMissingOffset() throws Exception {
        JSONObject fit = new JSONObject().put("a", 0.0).put("b", 0.0);
        JSONObject entry = new JSONObject().put("fit", fit).put("offset_ms", 33.0);
        entry.put("pieces", new JSONObject().put("p", new JSONObject().put("valid", true).put("beat", 50.0)
                .put("median_ms", 10.0)));
        assertEquals(10.0, Calibration.fitResidualMs(entry), 0);
        assertEquals(0.0, Calibration.tapOffsetMs(entry, 50.0), 0);       // residual == FIT_MAX_RESID_MS: the fit
        entry.put("pieces", new JSONObject().put("p", new JSONObject().put("valid", true).put("beat", 50.0)
                .put("median_ms", 10.5)));
        assertEquals(33.0, Calibration.tapOffsetMs(entry, 50.0), 0);      // above it: the single offset
        assertEquals(0.0, Calibration.tapOffsetMs(new JSONObject(), 50.0), 0);
        assertEquals(0.0, Calibration.tapOffsetMs(new JSONObject().put("offset_ms", JSONObject.NULL), null), 0);
    }
}
