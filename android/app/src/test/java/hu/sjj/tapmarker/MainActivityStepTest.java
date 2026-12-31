package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNotSame;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.content.pm.PackageInfo;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Looper;
import android.os.SystemClock;
import android.text.TextUtils;
import android.widget.TextView;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowPackageManager;
import org.robolectric.shadows.ShadowToast;

import java.util.ArrayList;
import java.util.Arrays;

/** Mutation step 200: the position, lyrics, tap, output-routing and calibration-start code of MainActivity. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MainActivityStepTest {
    MainActivity a;

    @Before
    public void setUp() {
        Fixtures.installWeb();
        CalibrationFlow.cached = null;
        a = Fixtures.activity();
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        SongIndex.Song s = IndexTest.song(1, 1, "");
        a.songs.add(s);
        a.current = s;
        ShadowToast.reset();
    }

    @After
    public void tearDown() {
        a.player = null;
        CalibrationFlow.cached = null;
        CalibrationFlow.scores = null;
    }

    Player player(double heardSec, long[] seenNano) {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                if (seenNano != null) {
                    seenNano[0] = nano;
                }
                return heardSec * Fixtures.SR;
            }
        };
        a.player = p;
        return p;
    }

    CalibrationFlow calibrate() {
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        return a.cal;
    }

    // --- Player.heard ----------------------------------------------------------------------------------

    @Test
    public void heardTakesTheBlockThatStartsExactlyAtTheOutputPosition() {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0);
        p.track = PlaybackTest.fakeTrack(false, 0, 0, 512, false);
        p.blocks.add(new double[]{0, 1000, 1.0});
        p.blocks.add(new double[]{512, 5000, 0.5});
        assertEquals(5000, p.heard(0), 1e-9);
    }

    // --- tick, lyrics ----------------------------------------------------------------------------------

    void lyrics(String... texts) {
        a.curCues = new ArrayList<>();
        a.curText.clear();
        for (int i = 0; i < texts.length; i++) {
            SongIndex.Cue c = new SongIndex.Cue();
            c.start = 10 * (i + 1);
            c.pid = 100 + i;
            a.curCues.add(c);
            a.curText.put(c.pid, texts[i]);
        }
        a.shownCue = -2;
    }

    @Test
    public void tickUpdatesTheLyrics() {
        a.showTapScreen();
        lyrics("one", "two");
        a.viewPos = 15;
        a.tick();
        assertEquals("one", a.curTv.getText().toString());
        assertEquals("two", a.nextTv.getText().toString());
    }

    @Test
    public void tickAdvancesTheCalibrationProgress() {
        CalibrationFlow c = calibrate();
        c.progress.setProgress(0);
        a.viewPos = a.duration() / 2;
        a.tick();
        assertEquals(MainActivity.PROGRESS_MAX / 2, c.progress.getProgress(), 1);
        assertTrue(c.progress.getProgress() > 0);
    }

    @Test
    public void aMarkerAtExactlyThePositionIsTheCurrentLine() {
        a.showTapScreen();
        lyrics("one", "two");
        a.viewPos = 10;
        a.updateLyrics();
        assertEquals(0, a.shownCue);
        assertEquals("one", a.curTv.getText().toString());
        a.viewPos = 20;
        a.updateLyrics();
        assertEquals(1, a.shownCue);
        assertEquals("one", a.prevTv.getText().toString());
        assertEquals("two", a.curTv.getText().toString());
    }

    @Test
    public void theHintReplacesTheOldPreviousAndNextLines() {
        a.showTapScreen();
        lyrics("one", "two", "three");
        a.viewPos = 25;
        a.updateLyrics();
        assertEquals("one", a.prevTv.getText().toString());
        assertEquals("three", a.nextTv.getText().toString());
        a.curText.clear();
        a.shownCue = -2;
        a.updateLyrics();
        assertEquals("", a.prevTv.getText().toString());
        assertEquals("(no lyrics for this song: press Download)", a.curTv.getText().toString());
        assertEquals("", a.nextTv.getText().toString());
    }

    @Test
    public void lyricLineIsStyledAsRequested() {
        TextView t = a.lyricLine(20, Color.RED, true);
        assertEquals(Color.RED, t.getCurrentTextColor());
        assertSame(Typeface.defaultFromStyle(Typeface.BOLD), t.getTypeface());
        assertEquals(2, t.getMaxLines());
        assertEquals(2, t.getMinLines());
        assertEquals(TextUtils.TruncateAt.END, t.getEllipsize());
        assertEquals(a.dp(10), t.getPaddingLeft());
        assertEquals(a.dp(10), t.getPaddingRight());
        assertEquals(0, t.getPaddingTop());
        assertEquals(0, t.getPaddingBottom());
        TextView n = a.lyricLine(20, Color.BLUE, false);
        assertEquals(Color.BLUE, n.getCurrentTextColor());
        assertNotSame(Typeface.defaultFromStyle(Typeface.BOLD), n.getTypeface());
    }

    @Test
    public void panelHeightIsThatOfTheCalibrationPanelDuringACalibration() {
        CalibrationFlow c = calibrate();
        assertNotNull(c.bottom);
        c.bottom.layout(0, 0, 100, 321);
        assertEquals(321, a.panelHeight());
    }

    // --- mark ------------------------------------------------------------------------------------------

    @Test
    public void markUsesTheTimeOfTheTouchEvent() {
        long[] seen = new long[1];
        player(2.0, seen);
        SystemClock.setCurrentTimeMillis(SystemClock.uptimeMillis() + 5000);   // uptime far from the 100 ms age
        long event = SystemClock.uptimeMillis() - 100;
        long before = System.nanoTime();
        a.mark(event);
        assertEquals(before - 100e6, (double) seen[0], 40e6);
        assertEquals(Arrays.asList(2.0), a.markTimes);
        assertTrue(a.marksView.getText().toString().startsWith("1 taps"));
    }

    static double lower(double t) {                      // m with m + 0.02 == t
        double m = t - 0.02;
        for (int i = 0; i < 8 && m + 0.02 != t; i++) {
            m = m + 0.02 < t ? Math.nextUp(m) : Math.nextDown(m);
        }
        assertEquals(t, m + 0.02, 0);
        return m;
    }

    static double upper(double t) {                      // m with m - 0.02 == t
        double m = t + 0.02;
        for (int i = 0; i < 8 && m - 0.02 != t; i++) {
            m = m - 0.02 < t ? Math.nextUp(m) : Math.nextDown(m);
        }
        assertEquals(t, m - 0.02, 0);
        return m;
    }

    @Test
    public void aTapExactly20MillisecondsFromAnotherOneIsADoubleTap() {
        double samples = 3.0 * Fixtures.SR + 123;
        double t = samples / a.sampleRate;
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return samples;
            }
        };
        a.player = p;
        a.markTimes.add(lower(t));                       // just after it
        a.mark(SystemClock.uptimeMillis());
        assertEquals(1, a.markTimes.size());
        a.markTimes.clear();
        a.markTimes.add(upper(t));                       // just before it
        a.mark(SystemClock.uptimeMillis());
        assertEquals(1, a.markTimes.size());
    }

    @Test
    public void theTapOffsetIsZeroDuringACalibration() throws Exception {
        CalibrationStore.put(a.prefs(), "K: k", new JSONObject().put("offset_ms", -300.0));
        a.outputKey = "K: k";
        Player p = player(1, null);
        assertEquals(-300.0, a.tapOffsetMs(p), 1e-9);
        calibrate();
        assertEquals(0, a.tapOffsetMs(p), 0);
    }

    // --- appVersion ------------------------------------------------------------------------------------

    @Test
    public void appVersionIsTheVersionNameOrUnknown() {
        ShadowPackageManager spm = shadowOf(a.getPackageManager());
        PackageInfo pi = new PackageInfo();
        pi.packageName = a.getPackageName();
        pi.versionName = "3.4.5";
        spm.installPackage(pi);
        assertEquals("3.4.5", a.appVersion());
        pi.versionName = null;
        spm.installPackage(pi);
        assertEquals("unknown", a.appVersion());
        spm.removePackage(a.getPackageName());
        assertEquals("unknown", a.appVersion());
    }

    // --- routed ----------------------------------------------------------------------------------------

    @Test
    public void duringACalibrationTheFlowDecidesOnTheOutput() {
        CalibrationFlow c = calibrate();
        Player p = player(1, null);
        a.routed(p, "A: one");
        assertEquals("A: one", c.key);
        assertSame(p, a.player);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void aPlayerThatIsNotRunningAnymoreIsOnlyRemembered() throws Exception {
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 1.0));
        Player p = player(1, null);
        p.key = "B: two";
        p.running = false;
        a.routed(p, "A: one");
        assertEquals("A: one", a.outputKey);
        assertSame(p, a.player);
        assertNull(ShadowToast.getLatestToast());
        assertFalse(a.calLoading);
    }

    @Test
    public void anotherPlayersOutputChangeNeverStopsTheCurrentOne() throws Exception {
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 1.0));
        Player current = player(1, null);
        current.key = "A: one";
        Player other = new Player(a, a.pcm, Fixtures.SR, 0);
        other.key = "A: one";
        other.running = true;
        a.routed(other, "B: two");                  // running, a new key, but not the current player
        assertEquals("B: two", other.key);
        assertSame(current, a.player);
        assertTrue(current.running);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void theFirstOutputOfACalibratedSongIsSilent() throws Exception {
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 1.0));
        Player p = player(1, null);
        a.routed(p, "A: one");
        assertSame(p, a.player);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void anUncalibratedOutputStopsThePlayerEvenWhileACalibrationLoads() {
        Player p = player(1, null);
        a.calLoading = true;
        a.routed(p, "NEW: x");
        assertNull(a.player);
        assertFalse(p.running);
    }

    // --- dropRecentTaps --------------------------------------------------------------------------------

    @Test
    public void dropRecentTapsRemovesTheTapsWithinTheGracePeriod() {
        long now = SystemClock.uptimeMillis();
        a.markTimes.addAll(Arrays.asList(1.0, 2.0));
        a.runTapUptimes.addAll(Arrays.asList(now - MainActivity.ROUTE_GRACE_MS, now - MainActivity.ROUTE_GRACE_MS - 1));
        a.runTapTimes.addAll(Arrays.asList(2.0, 1.0));
        a.dirty = false;
        assertEquals(1, a.dropRecentTaps());              // the one exactly at the limit goes, the older one stays
        assertEquals(Arrays.asList(1.0), a.markTimes);
        assertTrue(a.dirty);
        assertTrue(a.marksView.getText().toString().startsWith("1 taps"));
    }

    @Test
    public void dropRecentTapsCountsOnlyTapsThatAreStillThere() {
        long now = SystemClock.uptimeMillis();
        a.runTapUptimes.add(now);
        a.runTapTimes.add(9.0);                           // already removed by the user
        a.dirty = false;
        a.marksView.setText("untouched");
        assertEquals(0, a.dropRecentTaps());
        assertFalse(a.dirty);
        assertEquals("untouched", a.marksView.getText().toString());
        a.runTapUptimes.set(0, now - 5000);
        a.markTimes.add(9.0);
        assertEquals(0, a.dropRecentTaps());
        assertFalse(a.dirty);
        assertEquals(Arrays.asList(9.0), a.markTimes);
    }

    // --- startCalibration ------------------------------------------------------------------------------

    @Test
    public void startCalibrationIsIgnoredWhileOneIsOpen() {
        calibrate();
        ShadowToast.reset();
        a.startCalibration(null, "why");
        assertFalse(a.calLoading);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void startCalibrationStopsThePlayerAndSaysSo() {
        player(1, null);
        CalibrationFlow.cached = CalibrationFlowTest.material();
        Fixtures.idle();
        a.startCalibration(null, null);
        assertNull(a.player);
        assertTrue(a.calLoading);
        shadowOf(Looper.getMainLooper()).runOneTask();
        assertEquals("Loading the calibration pieces...", a.status.getText().toString());
        Fixtures.await(() -> a.cal != null);
    }
}
