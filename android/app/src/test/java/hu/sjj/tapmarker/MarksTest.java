package hu.sjj.tapmarker;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.app.AlertDialog;
import android.content.DialogInterface;
import android.view.KeyEvent;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.shadows.ShadowToast;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;

/** The tap list: adding, saving, loading and the editing functions of the tap screen. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MarksTest {
    static final double DURATION = 20;

    MainActivity a;
    SongIndex.Song s;

    @Before
    public void setUp() {
        a = Fixtures.activity();
        s = IndexTest.song(1, 1, "");
        a.songs.add(s);
        a.current = s;
        a.pcm = new short[(int) (Fixtures.SR * DURATION)];
        a.sampleRate = Fixtures.SR;
    }

    void taps(double... t) {
        a.markTimes.clear();
        for (double x : t) {
            a.markTimes.add(x);
        }
        a.marksChanged();
    }

    /** A running player (never started as a thread) that reports a fixed audible position in seconds. */
    Player fake(double heardSec) {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return heardSec * Fixtures.SR;
            }
        };
        a.player = p;
        return p;
    }

    String toast() {
        return ShadowToast.getTextOfLatestToast();
    }

    // --- text and file ---------------------------------------------------------------------------

    @Test
    public void markTextIsNumberedWithBothTimeFormats() {
        taps(1.5, 62.25);
        assertEquals("  1  00:01.500  (1.500 s)", a.markText(0));
        assertEquals("  2  01:02.250  (62.250 s)", a.markText(1));
    }

    @Test
    public void marksChangedRefreshesClicksAndShowsTheLastThree() {
        taps(1, 2, 3, 4);
        assertArrayEquals(new double[]{1.0 * Fixtures.SR, 2.0 * Fixtures.SR, 3.0 * Fixtures.SR, 4.0 * Fixtures.SR}, a.clickAt, 1e-6);
        String t = a.marksView.getText().toString();
        assertTrue(t.startsWith("4 taps\n"));
        assertFalse(t.contains("(1.000 s)"));
        assertTrue(t.contains("(4.000 s)"));
    }

    @Test
    public void loadMarksReadsTheTimesInOrder() throws Exception {
        Files.write(a.marksFile(s).toPath(), ("  2  00:03.000  (3.000 s)\njunk\n  1  00:01.000  (1.000 s)\n")
                .getBytes(StandardCharsets.UTF_8));
        a.viewPos = 7;
        a.dirty = true;
        a.loadMarks(s);
        assertEquals(Arrays.asList(1.0, 3.0), a.markTimes);
        assertEquals(0, a.viewPos, 0);
        assertFalse(a.dirty);
    }

    @Test
    public void loadMarksWithoutAFileIsEmpty() {
        taps(1);
        a.loadMarks(s);
        assertTrue(a.markTimes.isEmpty());
        assertEquals("0 taps\n", a.marksView.getText().toString());
    }

    @Test
    public void loadMarksReportsAnUnreadableFile() throws Exception {
        File f = a.marksFile(s);
        assertTrue(f.mkdir());                       // a folder where the file should be
        a.loadMarks(s);
        assertTrue(toast().startsWith("Could not read the taps"));
    }

    @Test
    public void persistWritesTheFileAndUpdatesTheLabel() throws Exception {
        taps(1.5, 2.5);
        a.dirty = true;
        a.persist(true);
        assertEquals("  1  00:01.500  (1.500 s)\n  2  00:02.500  (2.500 s)\n",
                new String(Files.readAllBytes(a.marksFile(s).toPath()), StandardCharsets.UTF_8));
        assertFalse(a.dirty);
        assertEquals("Ready: 1. Song 1   (saved, 2 taps)", a.selected.getText().toString());
    }

    @Test
    public void autoPersistSkipsUnchangedMarks() {
        taps(1);
        a.dirty = false;
        a.persist(true);
        assertFalse(a.marksFile(s).exists());
        a.persist(false);                               // a manual save writes anyway
        assertTrue(a.marksFile(s).exists());
    }

    @Test
    public void persistDeletesTheFileWhenNoTapIsLeft() throws Exception {
        taps(1);
        a.persist(false);
        taps();
        a.dirty = true;
        a.persist(true);
        assertFalse(a.marksFile(s).exists());
    }

    @Test
    public void persistWithoutASongDoesNothing() {
        taps(1);
        a.current = null;
        a.dirty = true;
        a.persist(false);
        assertTrue(a.dirty);
    }

    @Test
    public void persistReportsAWriteError() throws Exception {
        taps(1);
        File f = a.marksFile(s);
        assertTrue(f.mkdir());
        assertTrue(new File(f, "x").createNewFile());   // a non-empty folder cannot be written as a file
        a.dirty = true;
        a.persist(true);
        assertTrue(toast().startsWith("Save error"));
        assertTrue(a.dirty);
    }

    @Test
    public void saveMarksToastsOnlyForAManualSave() {
        taps(1, 2);
        ShadowToast.reset();
        a.saveMarks(true);
        assertNull(ShadowToast.getLatestToast());
        a.saveMarks(false);
        assertEquals("2 taps saved.", toast());
        ShadowToast.reset();
        a.current = null;
        a.saveMarks(false);
        assertNull(ShadowToast.getLatestToast());
    }

    // --- tapping ---------------------------------------------------------------------------------

    @Test
    public void markWithoutAPlayerDoesNothing() {
        a.mark(android.os.SystemClock.uptimeMillis());
        assertTrue(a.markTimes.isEmpty());
        Player p = fake(1);
        p.running = false;
        a.mark(android.os.SystemClock.uptimeMillis());
        assertTrue(a.markTimes.isEmpty());
    }

    @Test
    public void aDoubleTapIsNeitherStoredNorCountedForThisPlayback() {
        fake(3.0);
        a.mark(android.os.SystemClock.uptimeMillis());
        a.dirty = false;
        a.mark(android.os.SystemClock.uptimeMillis());              // the same audible position: a double tap
        assertEquals(Arrays.asList(3.0), a.markTimes);
        assertEquals(Arrays.asList(3.0), a.runTapTimes);
        assertEquals(1, a.runTapUptimes.size());
        assertFalse(a.dirty);
    }

    @Test
    public void marksLoadReplacesWhatTheListHeld() throws Exception {
        File f = a.marksFile(s);
        Files.write(f.toPath(), "  1  00:02.000  (2.000 s)\n".getBytes(StandardCharsets.UTF_8));
        java.util.List<Double> times = new java.util.ArrayList<>(Arrays.asList(9.0, 10.0));
        Marks.load(f, times);
        assertEquals(Arrays.asList(2.0), times);
    }

    @Test
    public void marksInsertTellsWhetherItInserted() {
        java.util.List<Double> times = new java.util.ArrayList<>(Arrays.asList(1.0));
        assertFalse(Marks.insert(times, 1.01));
        assertTrue(Marks.insert(times, 1.5));
        assertEquals(Arrays.asList(1.0, 1.5), times);
    }

    @Test
    public void marksRangeOfNoTapsIsEmptyForEveryScope() {
        java.util.List<Double> none = new java.util.ArrayList<>();
        assertEquals(0, Marks.range(none, -1, 2).length);
        assertEquals(0, Marks.range(none, 0, 1).length);
    }

    @Test
    public void marksShiftReturnsTheShiftItMadeEvenWhenClamped() {
        java.util.List<Double> times = new java.util.ArrayList<>(Arrays.asList(1.0, 2.0));
        assertEquals(0.1, Marks.shift(times, new int[]{0, 0}, 100, DURATION), 1e-9);
        assertEquals(1.1, times.get(0), 1e-9);
        assertEquals(0.899, Marks.shift(times, new int[]{0, 0}, 5000, DURATION), 1e-9);   // up to 1 ms before 2.0
        assertEquals(1.999, times.get(0), 1e-9);
    }

    @Test
    public void markStoresTheAudiblePositionInOrder() {
        taps(1, 5);
        fake(3.0);
        a.mark(android.os.SystemClock.uptimeMillis());
        assertEquals(Arrays.asList(1.0, 3.0, 5.0), a.markTimes);
        assertTrue(a.dirty);
        fake(7.5);
        a.mark(android.os.SystemClock.uptimeMillis());
        fake(0.2);
        a.mark(android.os.SystemClock.uptimeMillis());
        assertEquals(Arrays.asList(0.2, 1.0, 3.0, 5.0, 7.5), a.markTimes);
    }

    @Test
    public void aDoubleTapWithin20MillisecondsIsIgnored() {
        taps(1, 5);
        fake(1.01);
        a.mark(android.os.SystemClock.uptimeMillis());
        fake(4.99);
        a.mark(android.os.SystemClock.uptimeMillis());
        fake(1.0);
        a.mark(android.os.SystemClock.uptimeMillis());
        assertEquals(Arrays.asList(1.0, 5.0), a.markTimes);
        fake(1.03);                                     // 30 ms later: a new tap
        a.mark(android.os.SystemClock.uptimeMillis());
        assertEquals(3, a.markTimes.size());
    }

    @Test
    public void markCompensatesForTheAgeOfTheTouchEvent() {
        fake(2.0);
        a.mark(android.os.SystemClock.uptimeMillis() - 100);
        assertEquals(1, a.markTimes.size());
    }

    static final String S22_LIKE = "{\"offset_ms\": -57.0, \"fit\": {\"a\": -27.0, \"b\": -0.5}, \"pieces\": {"
            + "\"a\": {\"valid\": true, \"beat\": 0.0, \"median_ms\": -27.0},"
            + "\"b\": {\"valid\": true, \"beat\": 100.0, \"median_ms\": -77.0}}}";

    @Test
    public void theTapOffsetIsTheCalibrationOfTheOutputForTheSong() throws Exception {
        Player p = fake(2.0);
        assertEquals(0, a.tapOffsetMs(p), 0);                         // no calibration stored
        CalibrationStore.put(a.prefs(), "USB_HEADSET: H", new org.json.JSONObject(S22_LIKE));
        a.outputKey = "USB_HEADSET: H";
        java.util.Map<Integer, Double> scores = new java.util.HashMap<>();
        scores.put(1, 40.0);
        CalibrationFlow.scores = scores;
        try {
            assertEquals(-47.0, a.tapOffsetMs(p), 1e-9);              // the output known only from the activity
            p.key = "other: x";
            assertEquals(0, a.tapOffsetMs(p), 0);                     // the player's own output wins
            p.key = "USB_HEADSET: H";
            scores.clear();
            assertEquals(-57.0, a.tapOffsetMs(p), 1e-9);              // no score for the song: the single offset
            a.current = null;
            assertEquals(-57.0, a.tapOffsetMs(p), 1e-9);
            a.outputKey = null;
            p.key = null;
            assertEquals(0, a.tapOffsetMs(p), 0);
        } finally {
            CalibrationFlow.scores = null;
        }
    }

    @Test
    public void markSubtractsTheTapOffset() throws Exception {
        long[] seen = new long[1];
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                seen[0] = nano;
                return 2.0 * Fixtures.SR;
            }
        };
        a.player = p;
        long before = System.nanoTime();
        a.mark(android.os.SystemClock.uptimeMillis());
        long raw = seen[0] - before;                                  // no calibration: the time of the event
        CalibrationStore.put(a.prefs(), "K: k", new org.json.JSONObject().put("offset_ms", -300.0));
        p.key = "K: k";
        a.markTimes.clear();
        before = System.nanoTime();
        a.mark(android.os.SystemClock.uptimeMillis());
        long late = seen[0] - before;                                  // taps 300 ms early: heard 300 ms later
        assertEquals(300e6, late - raw, 50e6);
    }

    @Test
    public void volumeKeysTap() {
        fake(2.0);
        long now = android.os.SystemClock.uptimeMillis();
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_DOWN, new KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_DOWN, 0)));
        assertEquals(1, a.markTimes.size());
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_UP, new KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_VOLUME_UP, 1)));
        assertEquals(1, a.markTimes.size());            // a held key repeats: not a tap
        assertFalse(a.onKeyDown(KeyEvent.KEYCODE_A, new KeyEvent(now, now, KeyEvent.ACTION_DOWN, KeyEvent.KEYCODE_A, 0)));
    }

    // --- editing ---------------------------------------------------------------------------------

    @Test
    public void selectedMarkIsTheNearestWithinHalfASecond() {
        taps(1, 2, 3);
        a.viewPos = 2.4;
        assertEquals(1, a.selectedMark());
        a.viewPos = 2.6;
        assertEquals(2, a.selectedMark());
        a.viewPos = 5;
        assertEquals(-1, a.selectedMark());
        taps();
        assertEquals(-1, a.selectedMark());
    }

    @Test
    public void scopeRangeRefusesWhilePlaying() {
        taps(1);
        fake(0);
        assertEquals(0, a.scopeRange().length);
        assertEquals("Editing works only while playback is stopped.", toast());
    }

    @Test
    public void scopeRangeWithoutTapsIsNull() {
        assertEquals(0, a.scopeRange().length);
    }

    @Test
    public void scopeRangeFollowsTheScope() {
        taps(1, 2, 3, 4);
        a.viewPos = 2;
        a.scope = 0;
        assertArrayEquals(new int[]{1, 1}, a.scopeRange());
        a.scope = 1;
        assertArrayEquals(new int[]{1, 3}, a.scopeRange());
        a.scope = 2;
        a.viewPos = 10;                                  // no tap under the line is fine for "all"
        assertArrayEquals(new int[]{0, 3}, a.scopeRange());
        a.scope = 0;
        assertEquals(0, a.scopeRange().length);
        assertEquals("Drag the view so that a tap lies on the green line.", toast());
    }

    @Test
    public void shiftMovesOneTapAndKeepsItUnderTheLine() {
        taps(1, 2, 3);
        a.viewPos = 2;
        a.shiftMarks(50);
        assertEquals(2.05, a.markTimes.get(1), 1e-9);
        assertEquals(2.05, a.viewPos, 1e-9);
        assertTrue(a.marksFile(s).exists());             // persisted at once
        a.shiftMarks(-10);
        assertEquals(2.04, a.markTimes.get(1), 1e-9);
    }

    @Test
    public void shiftNeverPassesTheNeighbourOrTheEnds() {
        taps(1, 1.03, 19.99);
        a.viewPos = 1;
        a.shiftMarks(50);
        assertEquals(1.029, a.markTimes.get(0), 1e-9);
        a.viewPos = 1.03;
        a.shiftMarks(-50);
        assertEquals(1.03, a.markTimes.get(1), 1e-9);    // blocked by the tap before it
        a.viewPos = 19.99;
        a.shiftMarks(50);
        assertEquals(DURATION, a.markTimes.get(2), 1e-6);
        taps(0.02);
        a.viewPos = 0.02;
        a.shiftMarks(-50);
        assertEquals(0, a.markTimes.get(0), 1e-9);
    }

    @Test
    public void shiftOfLaterTapsMovesThemTogether() {
        taps(1, 2, 3, 4);
        a.viewPos = 2;
        a.scope = 1;
        a.shiftMarks(10);
        assertEquals(Arrays.asList(1.0, 2.01, 3.01, 4.01), a.markTimes);
        a.scope = 2;
        a.viewPos = 10;
        a.shiftMarks(-10);
        assertEquals(0.99, a.markTimes.get(0), 1e-9);
        assertEquals(10, a.viewPos, 0);                  // nothing was selected: the line stays
    }

    @Test
    public void shiftWithNothingToShiftIsIgnored() {
        a.shiftMarks(10);
        assertFalse(a.dirty);
    }

    @Test
    public void deleteOneTapAtOnce() {
        taps(1, 2, 3);
        a.viewPos = 2;
        a.deleteMarks();
        assertEquals(Arrays.asList(1.0, 3.0), a.markTimes);
        assertEquals(2, a.viewPos, 0);
        assertTrue(a.dirty || a.marksFile(s).exists());
    }

    @Test
    public void deleteTheLaterTapsAsksFirst() {
        taps(1, 2, 3, 4);
        a.viewPos = 3;
        a.scope = 1;
        a.deleteMarks();
        AlertDialog d = ShadowAlertDialog.getLatestAlertDialog();
        assertEquals("2 taps will be deleted. Are you sure?", org.robolectric.Shadows.shadowOf(d).getMessage().toString());
        d.getButton(DialogInterface.BUTTON_NEGATIVE).performClick();
        Fixtures.idle();
        assertEquals(4, a.markTimes.size());
        a.deleteMarks();
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertEquals(Arrays.asList(1.0, 2.0), a.markTimes);
        assertEquals(2.0, a.viewPos, 0);                 // ready to go on after the last remaining tap
    }

    @Test
    public void deleteAllGoesBackToTheStart() {
        taps(1, 2);
        a.scope = 2;
        a.viewPos = 1.5;
        a.deleteMarks();
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertTrue(a.markTimes.isEmpty());
        assertEquals(0, a.viewPos, 0);
        assertFalse(a.marksFile(s).exists());
    }

    @Test
    public void deleteWithNothingSelectedIsIgnored() {
        a.deleteMarks();
        assertNull(ShadowAlertDialog.getLatestAlertDialog());
    }

    @Test
    public void jumpGoesToThePreviousAndNextTap() {
        taps(1, 2, 3);
        a.viewPos = 2;
        a.jump(1);
        assertEquals(3, a.viewPos, 0);
        a.jump(1);
        assertEquals(3, a.viewPos, 0);                   // nothing after the last
        a.jump(-1);
        assertEquals(2, a.viewPos, 0);
        a.jump(-1);
        a.jump(-1);
        assertEquals(1, a.viewPos, 0);
        a.viewPos = 2.5;
        a.jump(-1);
        assertEquals(2, a.viewPos, 0);
    }

    @Test
    public void jumpIsIgnoredWhilePlaying() {
        taps(1, 2);
        a.viewPos = 1;
        fake(0);
        a.jump(1);
        assertEquals(1, a.viewPos, 0);
    }

    // --- resume and start over -----------------------------------------------------------------------

    @Test
    public void resumePutsTheLineTwoSecondsBeforeTheLastTap() {
        taps(1, 9);
        a.resume(false);
        assertEquals(7, a.viewPos, 0);
        taps(1);
        a.resume(false);
        assertEquals(0, a.viewPos, 0);
        taps();
        a.viewPos = 4;
        a.resume(false);
        assertEquals(4, a.viewPos, 0);
        assertNull(a.player);
    }

    @Test
    public void resumeCanStartPlaying() {
        taps(5);
        a.resume(true);
        assertNotNull(a.player);
        a.stopPlayer();
    }

    @Test
    public void restartWithoutTapsDoesNotAsk() {
        a.viewPos = 3;
        a.restart(false);
        assertEquals(0, a.viewPos, 0);
        assertNull(ShadowAlertDialog.getLatestAlertDialog());
    }

    @Test
    public void restartAsksBeforeDroppingTheTaps() {
        taps(1, 2);
        a.restart(true);
        AlertDialog d = ShadowAlertDialog.getLatestAlertDialog();
        assertEquals("All 2 taps will be deleted. Are you sure?", org.robolectric.Shadows.shadowOf(d).getMessage().toString());
        d.getButton(DialogInterface.BUTTON_NEGATIVE).performClick();
        Fixtures.idle();
        assertEquals(2, a.markTimes.size());
        a.restart(true);
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertTrue(a.markTimes.isEmpty());
        assertNotNull(a.player);
        a.stopPlayer();
    }

    @Test
    public void restartStopsTheRunningPlayerRefreshesTheTapListAndStartsOnlyOnRequest() {
        taps(1, 2);
        Player p = fake(3);
        a.restart(false);
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertNull(a.player);
        assertFalse(p.running);
        assertTrue(a.markTimes.isEmpty());
        assertTrue(a.dirty);
        assertEquals(0, a.viewPos, 0);
        assertTrue(a.marksView.getText().toString().startsWith("0 taps"));
    }

    @Test
    public void askResumeOffersTheThreeChoices() {
        taps(1, 9);
        a.askResume();
        AlertDialog d = ShadowAlertDialog.getLatestAlertDialog();
        assertEquals("Last tap: 00:09.000", org.robolectric.Shadows.shadowOf(d).getMessage().toString());
        d.getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertEquals(7, a.viewPos, 0);
        a.askResume();
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_NEUTRAL).performClick();
        Fixtures.idle();
        assertEquals(2, a.markTimes.size());
        a.askResume();
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_NEGATIVE).performClick();
        Fixtures.idle();
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertTrue(a.markTimes.isEmpty());
    }
}
