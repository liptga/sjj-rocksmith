package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlertDialog;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.shadows.ShadowToast;

import java.io.File;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/** The tap calibration flow of the app (CalibrationFlow) and the output checks of MainActivity around it. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CalibrationFlowTest {
    static final int N_REF = 20;
    MainActivity a;

    @Before
    public void setUp() {
        CalibrationFlow.cached = null;
        CalibrationFlow.decoder = Mp3Decoder::decode;
    }

    @After
    public void tearDown() {
        if (a != null) {
            a.stopPlayer();
        }
        CalibrationFlow.cached = null;
        CalibrationFlow.decoder = Mp3Decoder::decode;
    }

    /** A fake piece: `seconds` of silence with N_REF reference onsets 0.5 s apart from 1.0 s on. */
    static CalibrationFlow.Piece piece(String stem, Double beat, double seconds) {
        CalibrationFlow.Piece p = new CalibrationFlow.Piece();
        p.stem = stem;
        p.title = "Title " + stem;
        p.tap = "Tap " + stem;
        p.beat = beat;
        p.ref = new double[N_REF];
        for (int i = 0; i < N_REF; i++) {
            p.ref[i] = 1.0 + 0.5 * i;
        }
        p.pcm = new short[(int) (seconds * Fixtures.SR)];
        p.sampleRate = Fixtures.SR;
        p.spec = Spectrogram.spectrogram(p.pcm, p.sampleRate);
        return p;
    }

    static List<CalibrationFlow.Piece> material() {
        return new ArrayList<>(Arrays.asList(piece("cal_a", 0.0, 0.2), piece("cal_b", 100.0, 0.2)));
    }

    /** Starts a calibration on fake material and waits until its screen is up. */
    CalibrationFlow calibrate(Runnable then) {
        CalibrationFlow.cached = material();
        a.startCalibration(then, null);
        Fixtures.await(() -> a.cal != null);
        return a.cal;
    }

    /** The taps of the piece on the screen: every reference onset + `devMs`. */
    void tapAll(CalibrationFlow c, double devMs) {
        a.markTimes.clear();
        for (double r : c.current().ref) {
            a.markTimes.add(r + devMs / 1000);
        }
    }

    static AlertDialog latest() {
        return (AlertDialog) ShadowAlertDialog.getLatestDialog();
    }

    static void press(AlertDialog d, int which) {
        Button b = d.getButton(which);
        assertNotNull(b);
        b.performClick();
        Fixtures.idle();
    }

    // --- the material ----------------------------------------------------------------------------------

    @Test
    public void songScoresComeFromTheAssets() {
        a = Fixtures.activity();
        CalibrationFlow.scores = null;
        Map<Integer, Double> m = CalibrationFlow.songScores(a);
        assertEquals(164, m.size());
        assertTrue(m.get(1) >= 0 && m.get(164) <= 100);
        assertSame(m, CalibrationFlow.songScores(a));             // read once
        CalibrationFlow.scores = null;
    }

    @Test
    public void parseSongScores() {
        Map<Integer, Double> m = CalibrationFlow.parseSongScores("{\"scores\": {\"3\": 12.5, \"10\": 0}}");
        assertEquals(2, m.size());
        assertEquals(12.5, m.get(3), 0);
        assertEquals(0, m.get(10), 0);
        assertTrue(CalibrationFlow.parseSongScores("").isEmpty());
        assertTrue(CalibrationFlow.parseSongScores("{\"scores\": {}}").isEmpty());
        assertTrue(CalibrationFlow.parseSongScores("{\"scores\": {\"1\": 2, \"x\": 3}}").isEmpty());
    }

    @Test
    public void materialComesFromTheAssets() throws Exception {
        a = Fixtures.activity();
        List<File> decoded = new ArrayList<>();
        CalibrationFlow.decoder = f -> {
            decoded.add(f);
            Mp3Decoder.Decoded d = new Mp3Decoder.Decoded();
            d.pcm = new short[4410];
            d.sampleRate = Fixtures.SR;
            return d;
        };
        List<CalibrationFlow.Piece> m = CalibrationFlow.material(a);
        assertEquals(4, m.size());
        assertEquals("cal_01_morse", m.get(0).stem);
        assertEquals("Morse SOS", m.get(0).title);
        assertEquals(85.3, m.get(0).beat, 1e-9);
        assertEquals(72, m.get(0).ref.length);
        assertEquals(128, m.get(3).ref.length);
        assertTrue(m.get(2).tap.contains("trumpet"));
        for (int i = 1; i < m.get(1).ref.length; i++) {
            assertTrue(m.get(1).ref[i] > m.get(1).ref[i - 1]);
        }
        assertEquals(4, decoded.size());
        assertTrue(decoded.get(0).getName().equals("cal_01_morse.mp3") && decoded.get(0).length() > 1000);
        assertNotNull(m.get(0).spec);
        assertSame(m, CalibrationFlow.material(a));              // decoded once
    }

    @Test
    public void parseMarksAndTheHelpers() {
        assertEquals(2, CalibrationFlow.parseMarks("  2  00:02.000  (2.000 s)\nnothing\n  1  00:01.500  (1.500 s)\n").length);
        assertEquals(1.5, CalibrationFlow.parseMarks("  2  00:02.000  (2.000 s)\n  1  00:01.500  (1.500 s)")[0], 0);
        assertEquals("-", CalibrationFlow.ms(null));
        assertEquals("2.5", CalibrationFlow.ms(2.5));
        assertEquals("-", CalibrationFlow.offset(null));
        assertEquals("-3.0 ms", CalibrationFlow.offset(-3.0));
        assertFalse(CalibrationFlow.device().isEmpty());
    }

    @Test
    public void materialThatCannotBeLoadedIsReported() {
        a = Fixtures.activity();
        CalibrationFlow.decoder = f -> {
            throw new Exception("broken mp3");
        };
        a.startCalibration(null, "why");
        assertEquals("why", ShadowToast.getTextOfLatestToast());
        Fixtures.await(() -> !a.calLoading);
        assertNull(a.cal);
        assertTrue(a.status.getText().toString().contains("broken mp3"));
    }

    // --- the flow ------------------------------------------------------------------------------------

    @Test
    public void theSongIsPutAsideAndRestored() {
        a = Fixtures.activity();
        short[] song = new short[1000];
        a.pcm = song;
        a.sampleRate = 22050;
        a.markTimes.addAll(Arrays.asList(1.0, 2.0));
        a.viewPos = 1.5;
        a.marksChanged();
        CalibrationFlow c = calibrate(null);
        assertNotSame(song, a.pcm);
        assertEquals(Fixtures.SR, a.sampleRate);
        assertTrue(a.markTimes.isEmpty());
        assertEquals(0, a.clickAt.length);
        assertEquals("[1]", c.pieceBtns.get(0).getText().toString());
        assertEquals("Title cal_a", c.titleTv.getText().toString());
        assertTrue(c.infoTv.getText().toString().contains("beat tightness 0"));
        assertTrue(c.infoTv.getText().toString().contains("known once the piece plays"));
        c.back();                                   // nothing tapped: no question
        assertNull(a.cal);
        assertSame(song, a.pcm);
        assertEquals(22050, a.sampleRate);
        assertEquals(Arrays.asList(1.0, 2.0), a.markTimes);
        assertEquals(1.5, a.viewPos, 0);
        assertEquals(2, a.clickAt.length);
        assertFalse(a.inTapScreen);
    }

    @Test
    public void tapsOfAPieceAreNeverWritten() throws Exception {
        a = Fixtures.activity();
        a.current = IndexTest.song(5, 1, "");
        calibrate(null);
        a.markTimes.add(1.0);
        a.dirty = true;
        a.persist(false);
        assertFalse(a.marksFile(a.current).exists());
    }

    @Test
    public void allPiecesTappedGiveAGoodResultThatIsSaved() throws Exception {
        a = Fixtures.uncalibrated();
        boolean[] ran = {false};
        CalibrationFlow c = calibrate(() -> ran[0] = true);
        c.routed("BUILTIN_SPEAKER: phone");
        assertTrue(c.infoTv.getText().toString().contains("BUILTIN_SPEAKER: phone"));
        tapAll(c, 50);
        c.ended(true);
        assertEquals(1, c.index);                   // the next piece without a result
        assertTrue(a.markTimes.isEmpty());
        assertEquals("1 ✓", c.pieceBtns.get(0).getText().toString());
        tapAll(c, 50);
        c.ended(true);
        assertNotNull(c.result);
        assertTrue(c.result.ok);
        assertEquals(50, c.result.offset, 1e-6);
        AlertDialog d = latest();
        assertEquals("Your tap delay: +50 ms", shadowOf(d).getTitle().toString());
        assertEquals("Save", d.getButton(AlertDialog.BUTTON_POSITIVE).getText().toString());
        assertTrue(c.resultText(c.result).contains("The calibration is good"));
        assertTrue(c.resultText(c.result).contains("2. Title cal_b (beat 100)"));
        press(d, AlertDialog.BUTTON_POSITIVE);
        assertNull(a.cal);
        assertTrue(ran[0]);
        JSONObject e = CalibrationStore.get(a.prefs(), "BUILTIN_SPEAKER: phone");
        assertEquals(50, e.getDouble("offset_ms"), 1e-6);
        assertTrue(e.getJSONObject("pieces").has("cal_b"));
        assertFalse(e.getString("app_version").isEmpty());
        assertTrue(ShadowToast.getTextOfLatestToast().contains("+50.0 ms"));
    }

    @Test
    public void aFailingPieceIsRepeated() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 20);
        c.ended(true);
        a.markTimes.clear();                        // piece 2 not tapped at all
        c.ended(true);
        assertFalse(c.result.ok);
        assertEquals(Arrays.asList("cal_b"), c.result.failing);
        String text = c.resultText(c.result);
        assertTrue(text, text.contains("NOT VALID") && text.contains("Title cal_b (a piece needs 80 %"));
        AlertDialog d = latest();
        assertEquals("Repeat failing pieces", d.getButton(AlertDialog.BUTTON_POSITIVE).getText().toString());
        press(d, AlertDialog.BUTTON_POSITIVE);
        assertEquals(1, c.index);
        assertTrue(c.results.containsKey("cal_a"));
        assertFalse(c.results.containsKey("cal_b"));
        assertNull(c.result);
        tapAll(c, 20);
        c.ended(true);                              // the last missing one: the result again
        assertTrue(c.result.ok);
        press(latest(), AlertDialog.BUTTON_NEUTRAL);    // back to the pieces, all kept
        assertEquals(0, c.index);
        assertEquals(2, c.results.size());
    }

    @Test
    public void repeatTakesAllPiecesWhenNoneFailed() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 0);
        c.ended(true);
        tapAll(c, 0);
        c.ended(true);
        c.result.ok = false;                        // valid pieces, but (say) a too large SE
        c.repeat();
        assertTrue(c.results.isEmpty());
        assertEquals(0, c.index);
    }

    @Test
    public void theResultTextExplainsWhatIsMissing() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        Calibration.Result r = new Calibration.Result();
        assertTrue(c.resultText(r).contains("no piece could be used"));
        assertTrue(c.resultText(r).startsWith("Output: unknown: unknown"));
        r.offset = 1.0;
        r.se = 9.0;
        r.fit = new double[]{3, -0.4};
        String t = c.resultText(r);
        assertTrue(t, t.contains("standard error is above 5 ms") && t.contains("+3 ms -40 ms per 100 points"));
        c.results.clear();
        c.showResult();
        assertEquals("No usable piece", shadowOf(latest()).getTitle().toString());
        assertEquals("Repeat all pieces", latest().getButton(AlertDialog.BUTTON_POSITIVE).getText().toString());
        c.save();                                   // not ok: nothing stored
        assertNull(CalibrationStore.get(a.prefs(), "unknown: unknown"));
    }

    @Test
    public void aRunThatDoesNotReachTheEndStartsOver() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        a.markTimes.add(1.0);
        c.ended(false);
        assertTrue(a.markTimes.isEmpty());
        assertTrue(c.results.isEmpty());
        assertEquals(0, c.index);
    }

    @Test
    public void aPieceIsPlayedAtFullSpeedToItsEnd() throws Exception {
        a = Fixtures.activity();
        a.speed = 0.5f;
        CalibrationFlow c = calibrate(null);
        c.start();
        Player p = a.player;
        assertNotNull(p);
        assertEquals("Stop", c.playBtn.getText().toString());
        p.join(20000);
        Fixtures.await(() -> c.results.containsKey("cal_a"));
        assertEquals(1.0, p.blocks.get(0)[2], 0);
        assertEquals(1, c.index);
        assertNull(a.player);
        assertEquals("▶ Tap", c.playBtn.getText().toString());
    }

    @Test
    public void playStopAgainAndThePieceButtons() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));          // long enough to stay playing
        c.setPiece(0);
        c.toggle();
        assertNotNull(a.player);
        a.markTimes.add(0.1);
        c.toggle();                                 // Stop: the run is dropped
        assertNull(a.player);
        assertTrue(a.markTimes.isEmpty());
        c.again();
        assertNotNull(a.player);
        Player first = a.player;
        a.markTimes.add(0.7);
        c.start();                                  // already playing: nothing (the run is not reset either)
        assertSame(first, a.player);
        assertEquals(Arrays.asList(0.7), a.markTimes);
        c.again();
        assertFalse(first == a.player);
        c.pieceBtns.get(1).performClick();
        assertNull(a.player);
        assertEquals(1, c.index);
        assertEquals("[2]", c.pieceBtns.get(1).getText().toString());
        c.tick();
        assertEquals(0, c.progress.getProgress());
    }

    @Test
    public void aTouchOrAVolumeKeyStartsAStoppedPiece() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        TapView v = (TapView) c.screen.getChildAt(0);
        long t = SystemClock.uptimeMillis();
        v.onTouchEvent(MotionEvent.obtain(t, t, MotionEvent.ACTION_MOVE, 10, 10, 0));    // no drag
        assertEquals(0, a.viewPos, 0);
        assertNull(a.player);
        v.onTouchEvent(MotionEvent.obtain(t, t, MotionEvent.ACTION_DOWN, 10, 10, 0));
        assertNotNull(a.player);
        c.toggle();
        a.onKeyDown(KeyEvent.KEYCODE_VOLUME_UP, new KeyEvent(t, t, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_UP, 0));
        assertNotNull(a.player);
        assertTrue(a.panelHeight() > 0);
    }

    @Test
    public void anOutputChangeStartsTheCalibrationAgain() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.routed("A: one");
        tapAll(c, 10);
        c.ended(true);
        c.routed("A: one");                         // the same output: nothing
        assertEquals(1, c.results.size());
        c.routed("B: two");
        assertEquals("B: two", c.key);
        assertTrue(c.results.isEmpty());
        assertEquals(0, c.index);
        assertNotNull(c.dialog);
        c.start();                                  // not while the message is up
        assertNull(a.player);
        press(latest(), AlertDialog.BUTTON_POSITIVE);
        assertNull(c.dialog);
    }

    @Test
    public void cancellingAsksOnceSomethingWasTapped() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        c.start();
        a.markTimes.add(0.5);
        a.onBackPressed();                          // stops; the run is dropped, nothing tapped is left -> closes
        assertNull(a.cal);
        c = calibrate(null);
        tapAll(c, 10);
        c.ended(true);
        c.back();
        AlertDialog d = latest();
        press(d, AlertDialog.BUTTON_NEGATIVE);      // go on
        assertSame(c, a.cal);
        c.back();
        press(latest(), AlertDialog.BUTTON_POSITIVE);
        assertNull(a.cal);
        assertFalse(a.inTapScreen);
    }

    @Test
    public void goingOnBeforeAnyResultShowsNoResult() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 10);
        c.ended(true);                              // one piece done: no overall result yet
        assertNull(c.result);
        c.back();
        AlertDialog d = latest();
        press(d, AlertDialog.BUTTON_NEGATIVE);      // go on
        assertSame(d, latest());                    // no result dialog
        assertNull(c.result);
    }

    @Test
    public void startWaitsWhileAMessageIsUp() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        c.dialog = new AlertDialog.Builder(a).setMessage("question").show();
        c.start();
        assertNull(a.player);
        c.dialog.dismiss();
        c.dialog = null;
        c.start();                                  // the same piece plays once the message is gone
        assertNotNull(a.player);
        a.stopPlayer();
    }

    @Test
    public void aSecondCalibrationWaitsForTheFirstToLoad() {
        a = Fixtures.activity();
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.player = p;
        a.calLoading = true;
        a.startCalibration(null, null);
        assertSame(p, a.player);                    // not even stopped
        assertNull(a.cal);
    }

    @Test
    public void anOutputChangeOfAStoppedPlayerIsOnlyRemembered() {
        a = Fixtures.activity();
        CalibrationFlow.cached = material();
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        p.running = false;
        a.player = p;
        a.routed(p, "NEW: device");
        assertEquals("NEW: device", a.outputKey);
        assertSame(p, a.player);
        assertFalse(a.calLoading);
        assertNull(a.cal);
    }

    @Test
    public void finishStopsThePlayerClosesTheDialogAndRestoresTheSongTaps() {
        a = Fixtures.activity();
        a.markTimes.addAll(Arrays.asList(1.0, 2.0));
        boolean[] ran = {false};
        CalibrationFlow c = calibrate(() -> ran[0] = true);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        c.start();
        assertNotNull(a.player);
        tapAll(c, 10);
        c.dialog = new AlertDialog.Builder(a).setMessage("question").show();
        AlertDialog shown = c.dialog;
        c.finish(false);
        assertNull(a.player);
        assertFalse(shown.isShowing());
        assertNull(c.dialog);
        assertEquals(Arrays.asList(1.0, 2.0), a.markTimes);
        assertFalse(ran[0]);                                // only a saved calibration runs `then`
    }

    @Test
    public void finishReturnsToTheScreenOnlyAfterASaveFromTheTapScreen() {
        a = Fixtures.activity();
        a.openTapScreen();
        CalibrationFlow c = calibrate(null);
        assertTrue(c.fromTapScreen);
        c.finish(false);                                    // not saved: the main screen
        assertFalse(a.inTapScreen);
        assertNotNull(a.rootView.getParent());

        a.openTapScreen();
        c = calibrate(null);
        c.finish(true);                                     // saved from the tap screen: back there
        assertTrue(a.inTapScreen);
        assertNotNull(a.tapScreen.getParent());

        a.showMain();
        c = calibrate(null);
        assertFalse(c.fromTapScreen);
        c.finish(true);                                     // saved, but started from the main screen
        assertFalse(a.inTapScreen);
        assertNotNull(a.rootView.getParent());
    }

    @Test
    public void goOnFromTheResultShowsItAgain() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 10);
        c.ended(true);
        tapAll(c, 10);
        c.ended(true);
        AlertDialog result = latest();
        press(result, AlertDialog.BUTTON_NEGATIVE);         // Cancel on the result: asks
        press(latest(), AlertDialog.BUTTON_NEGATIVE);       // go on: the result again
        assertEquals("Save", latest().getButton(AlertDialog.BUTTON_POSITIVE).getText().toString());
    }

    // --- the output checks of the app ----------------------------------------------------------------

    @Test
    public void theTapScreenNeedsACalibration() {
        a = Fixtures.uncalibrated();
        assertTrue(a.needsCalibration());
        CalibrationFlow.cached = material();
        a.showTapScreen();
        Fixtures.await(() -> a.cal != null);
        assertFalse(a.inTapScreen);
        CalibrationFlow c = a.cal;
        tapAll(c, 30);
        c.ended(true);
        tapAll(c, 30);
        c.ended(true);
        press(latest(), AlertDialog.BUTTON_POSITIVE);       // save: then the tap screen opens
        assertTrue(a.inTapScreen);
        assertFalse(a.needsCalibration());                  // a calibration exists, the output is not known
        a.outputKey = "X: other";
        assertTrue(a.needsCalibration());
        a.outputKey = "unknown: unknown";
        assertFalse(a.needsCalibration());
    }

    @Test
    public void aSavedCalibrationReturnsToTheTapScreenItCameFrom() {
        a = Fixtures.activity();
        a.openTapScreen();
        CalibrationFlow c = calibrate(null);
        assertTrue(c.fromTapScreen);
        tapAll(c, 30);
        c.ended(true);
        tapAll(c, 30);
        c.ended(true);
        press(latest(), AlertDialog.BUTTON_POSITIVE);
        assertTrue(a.inTapScreen);
    }

    @Test
    public void aSongOnAnUncalibratedOutputStopsAndCalibrates() {
        a = Fixtures.activity();
        CalibrationFlow.cached = material();
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.player = p;
        a.routed(p, "NEW: device");
        assertNull(a.player);
        assertTrue(ShadowToast.getTextOfLatestToast().contains("NEW: device has no tap calibration"));
        Fixtures.await(() -> a.cal != null);
        assertEquals("NEW: device", a.outputKey);
    }

    @Test
    public void aSongOnACalibratedOutputPlaysOn() throws Exception {
        a = Fixtures.activity();
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 1.0));
        CalibrationStore.put(a.prefs(), "B: two", new JSONObject().put("offset_ms", 2.0));
        a.current = IndexTest.song(3, 1, "");
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.player = p;
        a.routed(p, "A: one");
        assertSame(p, a.player);
        a.routed(p, "A: one");
        assertSame(p, a.player);
        // taps of this playback: one long ago, one just now (on the new output, maybe)
        long now = SystemClock.uptimeMillis();
        a.markTimes.addAll(Arrays.asList(1.0, 2.0));
        a.runTapUptimes.addAll(Arrays.asList(now - 5000, now - 10));
        a.runTapTimes.addAll(Arrays.asList(1.0, 2.0));
        a.routed(p, "B: two");
        assertNull(a.player);
        assertEquals(Arrays.asList(1.0), a.markTimes);
        assertTrue(ShadowToast.getTextOfLatestToast().contains("the last 1 taps removed"));
        assertNull(a.cal);
        assertFalse(a.calLoading);
        a.routed(p, "C: three");                    // a player that is not the current one: only remembered
        assertEquals("C: three", a.outputKey);
        assertFalse(a.calLoading);
    }

    @Test
    public void anOutputChangeWithoutRecentTapsJustStops() throws Exception {
        a = Fixtures.activity();
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 1.0));
        CalibrationStore.put(a.prefs(), "B: two", new JSONObject().put("offset_ms", 2.0));
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.player = p;
        a.routed(p, "A: one");
        a.routed(p, "B: two");
        assertNull(a.player);
        assertTrue(ShadowToast.getTextOfLatestToast().endsWith("playback stopped."));
    }

    @Test
    public void theCalibrationsDialogListsAndCalibrates() throws Exception {
        a = Fixtures.uncalibrated();
        a.showCalibrations();
        AlertDialog d = latest();
        assertTrue(shadowOf(d).getMessage().toString().contains("No calibration yet."));
        assertTrue(shadowOf(d).getMessage().toString().contains("known once something plays"));
        press(d, AlertDialog.BUTTON_NEGATIVE);
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 12.34).put("se_ms", 1.5)
                .put("date", "2026-11-08T10:00:00"));
        CalibrationStore.put(a.prefs(), "B: two", new JSONObject().put("offset_ms", JSONObject.NULL)
                .put("se_ms", JSONObject.NULL));
        CalibrationStore.put(a.prefs(), "C: bad", new JSONObject());
        a.prefs().edit().putString(CalibrationStore.PREF, CalibrationStore.load(a.prefs()).put("D: no", 3).toString())
                .commit();
        a.outputKey = "A: one";
        a.showCalibrations();
        String msg = shadowOf(latest()).getMessage().toString();
        assertTrue(msg, msg.contains("▶ A: one\n   tap delay +12.3 ms, SE 1.5 ms, 2026-11-08T10:00:00"));
        assertTrue(msg, msg.contains("B: two\n   tap delay -, "));
        assertFalse(msg.contains("D: no"));
        CalibrationFlow.cached = material();
        press(latest(), AlertDialog.BUTTON_POSITIVE);
        Fixtures.await(() -> a.cal != null);
        a.startCalibration(null, null);             // one at a time
        assertFalse(a.calLoading);
    }

    @Test
    public void theMainScreenHasACalibrationButton() {
        a = Fixtures.activity();
        CalibrationFlow.cached = material();
        UiTest.button(a.rootView, "Calibration").performClick();
        assertEquals("Tap calibrations", shadowOf(latest()).getTitle().toString());
    }

    // --- mutation step 205 -----------------------------------------------------------------------------

    @Test
    public void beatScoreAndEmptyPieceList() throws Exception {
        assertNull(CalibrationFlow.beatScore(null));
        assertNull(CalibrationFlow.beatScore(new JSONObject("{}")));
        assertNull(CalibrationFlow.beatScore(new JSONObject("{\"score\": null}")));
        assertEquals(7.5, CalibrationFlow.beatScore(new JSONObject("{\"score\": 7.5}")), 0);
        a = Fixtures.activity();
        try {
            CalibrationFlow.loadPieces(a.getAssets(), a.getCacheDir(), new JSONArray());
            org.junit.Assert.fail("an empty list must be refused");
        } catch (Exception e) {
            assertTrue(e.getMessage().contains("no piece"));
        }
    }

    @Test
    public void theScreenIsBuiltAndWired() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        assertNotNull(c.screen.getParent());                                  // open() put it up
        assertTrue((a.getWindow().getDecorView().getSystemUiVisibility() & View.SYSTEM_UI_FLAG_FULLSCREEN) != 0);
        assertEquals(3, c.screen.getChildCount());
        LinearLayout bar = (LinearLayout) c.screen.getChildAt(1);
        assertSame(c.bottom, c.screen.getChildAt(2));
        assertEquals(LinearLayout.VERTICAL, bar.getOrientation());
        assertEquals(a.dp(14), bar.getPaddingTop());
        assertEquals(a.dp(6), bar.getPaddingLeft());
        assertEquals(Color.argb(110, 0, 0, 0), ((ColorDrawable) bar.getBackground()).getColor());
        assertEquals(2, bar.getChildCount());
        ViewGroup r1 = (ViewGroup) bar.getChildAt(0);
        ViewGroup r2 = (ViewGroup) bar.getChildAt(1);
        assertEquals(3, r1.getChildCount());
        assertEquals("◀ Cancel", ((Button) r1.getChildAt(0)).getText().toString());
        assertSame(c.playBtn, r1.getChildAt(1));
        assertEquals("Again", ((Button) r1.getChildAt(2)).getText().toString());
        assertEquals(3, r2.getChildCount());
        TextView pl = (TextView) r2.getChildAt(0);
        assertEquals("Piece ", pl.getText().toString());
        assertEquals(Color.WHITE, pl.getCurrentTextColor());
        assertSame(c.pieceBtns.get(0), r2.getChildAt(1));
        assertSame(c.pieceBtns.get(1), r2.getChildAt(2));

        LinearLayout bottom = c.bottom;
        assertEquals(LinearLayout.VERTICAL, bottom.getOrientation());
        assertEquals(Color.argb(140, 0, 0, 0), ((ColorDrawable) bottom.getBackground()).getColor());
        assertEquals(4, bottom.getChildCount());
        assertSame(c.infoTv, bottom.getChildAt(0));
        assertSame(c.titleTv, bottom.getChildAt(1));
        assertSame(c.tapTv, bottom.getChildAt(2));
        assertSame(c.progress, bottom.getChildAt(3));
        assertEquals(MainActivity.PROGRESS_MAX, c.progress.getMax());
        assertFalse(c.progress.isEnabled());
        assertEquals(a.dp(16), c.progress.getPaddingLeft());
        assertEquals(a.dp(14), c.progress.getPaddingBottom());
        assertEquals(a.dp(MainActivity.PROGRESS_H_DP), c.progress.getLayoutParams().height);

        // the buttons call the flow
        ((Button) r1.getChildAt(1)).performClick();
        assertNotNull(a.player);
        Player first = a.player;
        ((Button) r1.getChildAt(2)).performClick();
        assertNotNull(a.player);
        assertFalse(first == a.player);
        ((Button) r1.getChildAt(0)).performClick();
        assertNull(a.cal);
    }

    @Test
    public void pieceButtonsAreNumberedFromOne() {
        a = Fixtures.activity();
        CalibrationFlow c = new CalibrationFlow(a, material(), null, false);     // built, not shown yet
        assertEquals("1", c.pieceBtns.get(0).getText().toString());
        assertEquals("2", c.pieceBtns.get(1).getText().toString());
    }

    @Test
    public void startDoesNothingWhileADialogIsUpAndResetsAndShowsOtherwise() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        c.dialog = new AlertDialog.Builder(a).create();
        c.start();
        assertNull(a.player);
        c.dialog = null;
        a.markTimes.add(0.5);
        a.viewPos = 0.7;
        c.playBtn.setText("x");
        c.start();
        assertNotNull(a.player);
        assertTrue(a.markTimes.isEmpty());                                       // reset() dropped the taps
        assertEquals("Stop", c.playBtn.getText().toString());                    // show() ran
    }

    // --- mutation step 206 ------------------------------------------------------------------------------

    CalibrationFlow calibrate3() {
        CalibrationFlow.cached = new ArrayList<>(Arrays.asList(piece("cal_a", 0.0, 0.2), piece("cal_b", null, 0.2),
                piece("cal_c", 50.0, 0.2)));
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        return a.cal;
    }

    static TextView findText(View v, String text) {
        if (v instanceof TextView && text.equals(((TextView) v).getText().toString())) {
            return (TextView) v;
        }
        if (v instanceof ViewGroup) {
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++) {
                TextView f = findText(((ViewGroup) v).getChildAt(i), text);
                if (f != null) {
                    return f;
                }
            }
        }
        return null;
    }

    @Test
    public void theNextPieceWithoutAResultComesAfterTheCurrentOneFirst() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate3();
        c.setPiece(0);
        c.ended(true);
        assertEquals(1, c.index);                   // 1 and 2 are open: the next one
        c.ended(true);
        assertEquals(2, c.index);                   // only 2 is open
        c.setPiece(1);
        c.results.remove("cal_a");
        c.results.remove("cal_c");
        c.ended(true);
        assertEquals(2, c.index);                   // 0 and 2 open, current 1: 2 comes first
        c.ended(true);
        assertEquals(0, c.index);                   // wraps to the first open one
        a.markTimes.add(0.5);
        a.viewPos = 0.4;
        c.ended(true);                              // everything has a result: the result, run reset
        assertEquals(3, c.results.size());
        assertNotNull(c.result);
        assertTrue(a.markTimes.isEmpty());
        assertEquals(0, a.viewPos, 0);
        // wrap with two open pieces before the current one: the first of them
        c.dialog = null;
        c.results.remove("cal_a");
        c.results.remove("cal_b");
        c.setPiece(2);
        c.results.remove("cal_c");
        c.ended(true);
        assertEquals(0, c.index);
        c.results.clear();
        c.setPiece(0);
        c.ended(true);
        assertEquals(1, c.index);
    }

    @Test
    public void theInfoLineShowsPieceBeatDoneAndOutput() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate3();
        assertEquals("Piece 1 of 3   (beat tightness 0)\nOutput: known once the piece plays",
                c.infoTv.getText().toString());
        assertEquals("Tap cal_a - from the start to the end. Touch the screen or a volume key; while stopped it "
                + "starts the piece.", c.tapTv.getText().toString());
        c.key = "K: out";
        c.setPiece(1);                              // no beat score
        assertEquals("Piece 2 of 3\nOutput: K: out", c.infoTv.getText().toString());
        assertEquals("Tap cal_b - from the start to the end. Touch the screen or a volume key; while stopped it "
                + "starts the piece.", c.tapTv.getText().toString());
        c.ended(true);
        c.setPiece(1);
        assertEquals("Piece 2 of 3   (done - tap it again to replace it)\nOutput: K: out",
                c.infoTv.getText().toString());
        c.playBtn = null;
        c.show();                                   // no screen: nothing
    }

    @Test
    public void theProgressFollowsThePositionAndIsZeroWithoutDuration() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        a.viewPos = a.duration() / 2;
        c.tick();
        assertEquals(Math.round(0.5 * MainActivity.PROGRESS_MAX), c.progress.getProgress());
        a.viewPos = a.duration() * 5;
        c.tick();
        assertEquals(MainActivity.PROGRESS_MAX, c.progress.getProgress());
        a.pcm = new short[0];
        a.viewPos = 1;
        c.tick();
        assertEquals(0, c.progress.getProgress());
    }

    @Test
    public void theFirstOutputIsTakenAndAChangeStopsThePlayer() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.pieces.set(0, piece("cal_a", 0.0, 30));
        c.setPiece(0);
        c.routed("A: one");
        assertEquals("A: one", c.key);
        assertNull(c.dialog);                       // the first output is no change
        c.start();
        assertNotNull(a.player);
        c.routed("B: two");
        assertNull(a.player);
    }

    @Test
    public void theResultTextDetails() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate3();
        c.key = "A: one";
        tapAll(c, 0);
        c.ended(true);                              // piece 0 (beat 0)
        tapAll(c, 0);
        c.ended(true);                              // piece 1 (no beat)
        Calibration.Result r = new Calibration.Result();
        r.offset = 1.0;
        r.se = 2.0;
        r.nMatched = 7;
        for (CalibrationFlow.Piece p : c.pieces) {
            if (c.results.containsKey(p.stem)) {
                r.pieces.put(p.stem, c.results.get(p.stem));
            }
        }
        String t = c.resultText(r);
        assertTrue(t, t.startsWith("Output: A: one\nStandard error 2.0 ms, 7 taps matched\n"));
        assertTrue(t, t.contains("1. Title cal_a (beat 0)\n"));
        assertTrue(t, t.contains("2. Title cal_b\n"));
        assertTrue(t, t.contains("20 taps, 20 / 20 matched (100 %)"));
        assertTrue(t, t.contains(" - valid\n"));
        assertFalse(t, t.contains("NOT VALID"));
        Calibration.Result none = new Calibration.Result();
        assertFalse(c.resultText(none).contains("Standard error"));
        // failing pieces named exactly; no "no piece" reason beside them
        Calibration.Result bad = new Calibration.Result();
        bad.failing.add("cal_b");
        String bt = c.resultText(bad);
        assertTrue(bt, bt.contains("enough: Title cal_b (a piece needs"));
        assertFalse(bt, bt.contains("no piece could be used"));
        // the standard error limit itself is not above the limit
        Calibration.Result edge = new Calibration.Result();
        edge.se = Calibration.MAX_SE_MS;
        String et = c.resultText(edge);
        assertFalse(et, et.contains("standard error is above"));
        assertTrue(et, et.contains("no piece could be used"));
        edge.se = Calibration.MAX_SE_MS + 0.5;
        assertTrue(c.resultText(edge).contains("standard error is above 5 ms"));
    }

    @Test
    public void theResultDialogIsBuilt() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 0);
        c.ended(true);
        tapAll(c, 0);
        c.ended(true);
        AlertDialog d = latest();
        TextView t = findText(d.getWindow().getDecorView(), c.resultText(c.result));
        assertNotNull(t);
        android.widget.ScrollView sv = (android.widget.ScrollView) t.getParent();
        assertEquals(1, sv.getChildCount());
        assertEquals(a.dp(20), t.getPaddingLeft());
        assertEquals(a.dp(10), t.getPaddingTop());
        assertEquals(a.dp(20), t.getPaddingRight());
        assertEquals(a.dp(10), t.getPaddingBottom());
        assertEquals(android.graphics.Typeface.DEFAULT, t.getTypeface());
        press(d, AlertDialog.BUTTON_NEGATIVE);      // Cancel asks (taps exist)
        assertEquals("Tap calibration", shadowOf(latest()).getTitle().toString());
        assertSame(c, a.cal);
    }

    @Test
    public void saveWithoutResultOrWithAnUnstorableOneStoresNothing() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        c.result = null;
        c.save();                                   // no result: no crash
        assertNull(CalibrationStore.get(a.prefs(), "unknown: unknown"));
        c.result = new Calibration.Result();
        c.result.ok = true;
        c.result.offset = Double.NaN;               // JSON cannot hold it
        c.result.se = 1.0;
        c.save();
        assertTrue(ShadowToast.getTextOfLatestToast().startsWith("The calibration could not be saved"));
        assertSame(c, a.cal);                       // not finished
    }

    @Test
    public void cancelStopsAPlayingPieceAndKeepsTapsOfAStoppedOne() {
        a = Fixtures.activity();
        CalibrationFlow c = calibrate(null);
        tapAll(c, 0);
        c.ended(true);                              // piece 0 has a result
        c.pieces.set(1, piece("cal_b", 100.0, 30));
        c.setPiece(1);
        c.start();
        assertNotNull(a.player);
        c.back();
        assertNull(a.player);                       // stopped, the run dropped, results ask for confirmation
        assertNotNull(c.dialog);
        assertSame(c, a.cal);
        press(latest(), AlertDialog.BUTTON_NEGATIVE);
        // a stopped screen with taps but no result: the taps stay and the question is asked
        c.results.clear();
        c.dialog = null;
        a.markTimes.add(0.5);
        c.back();
        assertNotNull(c.dialog);
        assertEquals(Arrays.asList(0.5), a.markTimes);
        assertSame(c, a.cal);
    }

    static void assertNotSame(Object x, Object y) {
        assertFalse(x == y);
    }
}
