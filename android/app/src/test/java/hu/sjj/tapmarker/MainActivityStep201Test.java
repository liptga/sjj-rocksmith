package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlertDialog;
import android.database.DataSetObserver;
import android.graphics.Color;
import android.graphics.drawable.ColorDrawable;
import android.util.TypedValue;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.shadows.ShadowToast;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;

/** Mutation step 201: the calibration list, the tap list editing and the tap screen layout of MainActivity. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MainActivityStep201Test {
    MainActivity a;
    SongIndex.Song s;

    @Before
    public void setUp() {
        Fixtures.installWeb();
        CalibrationFlow.cached = null;
        a = Fixtures.activity();
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        s = IndexTest.song(1, 1, "");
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

    void taps(double... t) {
        a.markTimes.clear();
        for (double x : t) {
            a.markTimes.add(x);
        }
        a.marksChanged();
    }

    // --- startCalibration, showCalibrations ----------------------------------------------------------

    @Test
    public void theLoadingMessageIsClearedWhenTheCalibrationOpens() {
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        Fixtures.idle();
        assertEquals("", a.status.getText().toString());
    }

    @Test
    public void theCalibrationsDialogShowsTheCurrentOutputSortedAndMarked() throws Exception {
        a = Fixtures.uncalibrated();
        a.showCalibrations();
        assertTrue(shadowOf(ShadowAlertDialog.getLatestAlertDialog()).getMessage().toString()
                .contains("Current output: known once something plays\n"));
        CalibrationStore.put(a.prefs(), "B: two", new JSONObject().put("offset_ms", JSONObject.NULL)
                .put("se_ms", JSONObject.NULL));
        CalibrationStore.put(a.prefs(), "A: one", new JSONObject().put("offset_ms", 12.34).put("se_ms", 1.5)
                .put("date", "2026-11-08T10:00:00"));
        a.outputKey = "A: one";
        a.showCalibrations();
        String msg = shadowOf(ShadowAlertDialog.getLatestAlertDialog()).getMessage().toString();
        assertTrue(msg, msg.contains("Current output: A: one\n"));
        assertTrue(msg, msg.indexOf("A: one\n   tap delay") < msg.indexOf("B: two\n   tap delay"));
        assertTrue(msg, msg.contains("\nB: two\n   tap delay -, \n"));    // no marker, no SE
        assertTrue(msg, msg.contains("\n▶ A: one\n"));
        assertEquals(1, msg.split("▶", -1).length - 1);
        assertFalse(msg, msg.contains("No calibration yet."));
    }

    // --- marksChanged, loadMarks, persist --------------------------------------------------------------

    @Test
    public void noClickAtTapsDuringACalibration() {
        taps(1, 2);
        assertEquals(2, a.clickAt.length);
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        taps(1, 2);                                       // the flow may have emptied the list: set it again
        assertEquals(2, a.markTimes.size());
        assertEquals(0, a.clickAt.length);
    }

    @Test
    public void loadMarksWithoutAFileDoesNotComplain() {
        a.loadMarks(s);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void persistRefreshesTheSongList() {
        taps(1);
        a.dirty = true;
        int[] n = new int[1];
        a.adapter.registerDataSetObserver(new DataSetObserver() {
            @Override
            public void onChanged() {
                n[0]++;
            }
        });
        a.persist(true);
        assertEquals(1, n[0]);
    }

    // --- selectedMark, scopeRange, shiftMarks, deleteMarks, jump --------------------------------------

    @Test
    public void aTapExactlyHalfASecondAwayIsNotSelected() {
        taps(1.0);
        a.viewPos = 0.5;
        assertEquals(-1, a.selectedMark());
        taps(1.25, 1.75);
        a.viewPos = 1.5;
        assertEquals(0, a.selectedMark());               // equally near: the first one
    }

    @Test
    public void scopeRangeWithoutTapsIsNullEvenForAll() {
        a.scope = 2;
        assertEquals(0, a.scopeRange().length);
        assertNull(ShadowToast.getLatestToast());
    }

    @Test
    public void shiftingTheFirstTapKeepsItUnderTheLineAndRefreshesTheTexts() {
        taps(1, 2, 3);
        a.viewPos = 1;
        a.shiftMarks(50);
        assertEquals(1.05, a.viewPos, 1e-9);
        assertTrue(a.marksView.getText().toString().contains("(1.050 s)"));
        assertEquals(1.05 * a.sampleRate, a.clickAt[0], 1e-6);
    }

    @Test
    public void deletingRefreshesTheTextsAndSavesAtOnce() throws Exception {
        taps(1, 2, 3);
        a.viewPos = 2;
        a.deleteMarks();
        assertTrue(a.marksView.getText().toString().startsWith("2 taps"));
        assertEquals(2, a.clickAt.length);
        assertFalse(a.dirty);
        assertEquals("  1  00:01.000  (1.000 s)\n  2  00:03.000  (3.000 s)\n",
                new String(Files.readAllBytes(a.marksFile(s).toPath()), StandardCharsets.UTF_8));
    }

    @Test
    public void jumpBoundaries() {
        a.viewPos = 2;
        taps(a.viewPos + 0.001);                          // exactly 1 ms away is not "after" the line
        a.jump(1);
        assertEquals(2, a.viewPos, 0);
        taps(a.viewPos - 0.001);
        a.jump(-1);
        assertEquals(2, a.viewPos, 0);
        taps(1, 2, 3);
        a.jump(0);                                        // no direction: no move
        assertEquals(2, a.viewPos, 0);
        taps(0, 1);
        a.viewPos = 1;
        a.jump(-1);                                       // a tap at 0 s is a valid target
        assertEquals(0, a.viewPos, 0);
    }

    // --- small, showTapScreen, immersive, openTapScreen ------------------------------------------------

    @Test
    public void smallButtonsAreCompact() {
        Button b = a.small("x", v -> { });
        assertEquals(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 12,
                a.getResources().getDisplayMetrics()), b.getTextSize(), 0.01);
        assertEquals(0, b.getMinWidth());
        assertEquals(0, b.getMinimumWidth());
        assertEquals(0, b.getMinHeight());
        assertEquals(a.dp(40), b.getMinimumHeight());
        assertEquals(a.dp(8), b.getPaddingLeft());
        assertEquals(a.dp(8), b.getPaddingRight());
        assertEquals(0, b.getPaddingTop());
        assertEquals(0, b.getPaddingBottom());
    }

    @Test
    public void theCalibrationReasonNamesTheOutputWhenItIsKnown() {
        a = Fixtures.uncalibrated();
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.outputKey = "NEW: x";
        a.showTapScreen();
        assertEquals("The audio output NEW: x has no tap calibration yet: calibrate it first.",
                ShadowToast.getTextOfLatestToast());
        Fixtures.await(() -> a.cal != null);
    }

    @Test
    public void theCalibrationReasonWithoutAKnownOutput() {
        a.prefs().edit().clear().commit();               // the fixture calibration of setUp
        a = Fixtures.uncalibrated();
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.showTapScreen();
        assertEquals("Before the first tapping the taps are calibrated: tap four short pieces.",
                ShadowToast.getTextOfLatestToast());
        Fixtures.await(() -> a.cal != null);
    }

    @Test
    public void immersiveShowsTheViewFullScreen() {
        View v = new View(a);
        a.immersive(v);
        assertEquals(View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
                        | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_LAYOUT_STABLE,
                a.getWindow().getDecorView().getSystemUiVisibility());
        assertSame(v, ((ViewGroup) a.findViewById(android.R.id.content)).getChildAt(0));
    }

    static int color(View v) {
        return ((ColorDrawable) v.getBackground()).getColor();
    }

    @Test
    public void theTapScreenIsBuiltFromItsParts() {
        a.showTapScreen();
        FrameLayout t = a.tapScreen;
        assertSame(t, ((ViewGroup) a.findViewById(android.R.id.content)).getChildAt(0));
        assertTrue(a.inTapScreen);
        assertEquals(3, t.getChildCount());
        assertSame(a.tapView, t.getChildAt(0));
        assertEquals(-1, t.getChildAt(0).getLayoutParams().width);
        assertEquals(-1, t.getChildAt(0).getLayoutParams().height);
        LinearLayout bar = (LinearLayout) t.getChildAt(1);
        assertEquals(LinearLayout.VERTICAL, bar.getOrientation());
        assertEquals(a.dp(6), bar.getPaddingLeft());
        assertEquals(a.dp(14), bar.getPaddingTop());
        assertEquals(a.dp(6), bar.getPaddingRight());
        assertEquals(a.dp(4), bar.getPaddingBottom());
        assertEquals(Color.argb(110, 0, 0, 0), color(bar));
        assertEquals(3, bar.getChildCount());
        LinearLayout r3 = (LinearLayout) bar.getChildAt(2);
        assertEquals("−50", ((Button) r3.getChildAt(1)).getText().toString());
        assertEquals("−10", ((Button) r3.getChildAt(2)).getText().toString());
        assertEquals("+10", ((Button) r3.getChildAt(3)).getText().toString());
        assertEquals("+50", ((Button) r3.getChildAt(4)).getText().toString());
        LinearLayout p = a.bottomPanel;
        assertSame(p, t.getChildAt(2));
        assertEquals(LinearLayout.VERTICAL, p.getOrientation());
        assertEquals(Color.argb(140, 0, 0, 0), color(p));
        assertEquals(android.view.Gravity.BOTTOM, ((FrameLayout.LayoutParams) p.getLayoutParams()).gravity);
        assertEquals(4, p.getChildCount());
        assertSame(a.prevTv, p.getChildAt(0));
        assertSame(a.curTv, p.getChildAt(1));
        assertSame(a.nextTv, p.getChildAt(2));
        assertSame(a.progress, p.getChildAt(3));
        assertEquals(a.dp(MainActivity.PROGRESS_H_DP), a.progress.getLayoutParams().height);
        assertEquals(-1, a.progress.getLayoutParams().width);
        assertEquals(a.dp(16), a.progress.getPaddingLeft());
        assertEquals(a.dp(8), a.progress.getPaddingTop());
        assertEquals(a.dp(16), a.progress.getPaddingRight());
        assertEquals(a.dp(14), a.progress.getPaddingBottom());
    }

    @Test
    public void openingTheTapScreenAgainRefreshesThePlayLabel() {
        a.showTapScreen();
        assertEquals("Play", a.tapPlayBtn.getText().toString());
        a.player = new Player(a, a.pcm, Fixtures.SR, 0);
        a.openTapScreen();
        assertEquals("Stop", a.tapPlayBtn.getText().toString());
    }
}
