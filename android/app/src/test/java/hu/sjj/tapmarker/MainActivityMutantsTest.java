package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNotSame;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;

import android.app.Activity;
import android.app.Application;
import android.database.DataSetObserver;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Bundle;
import android.os.SystemClock;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Pins the layout built by MainActivity.onCreate, the key handling, the lifecycle calls and the language reloads. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class MainActivityMutantsTest {
    MainActivity a;

    @Before
    public void setUp() {
        Fixtures.installWeb();
        CalibrationFlow.cached = null;
        CalibrationFlow.decoder = Mp3Decoder::decode;
    }

    @After
    public void tearDown() {
        if (a != null) {
            a.player = null;
        }
        CalibrationFlow.cached = null;
        CalibrationFlow.decoder = Mp3Decoder::decode;
    }

    float sp(int v) {
        return TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, v, a.getResources().getDisplayMetrics());
    }

    void write(File f, String s) throws Exception {
        Files.write(f.toPath(), s.getBytes(StandardCharsets.UTF_8));
    }

    // --- the layout ----------------------------------------------------------------------------------

    @Test
    @Config(sdk = 34, qualifiers = "xxhdpi")
    public void layoutIsBuiltAsDesigned() {
        a = Fixtures.activity();
        assertTrue((a.getWindow().getAttributes().flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) != 0);

        // dp() multiplies by the density (3 here)
        assertEquals(30, a.dp(10));
        LinearLayout root = (LinearLayout) a.rootView;
        assertEquals(LinearLayout.VERTICAL, root.getOrientation());
        assertEquals(30, root.getPaddingLeft());
        assertEquals(90, root.getPaddingTop());
        assertEquals(30, root.getPaddingRight());
        assertEquals(30, root.getPaddingBottom());
        assertTrue(root.getFitsSystemWindows());
        assertNotNull(root.getParent());                           // setContentView(root)

        // the rows and their children
        LinearLayout top = (LinearLayout) a.downloadBtn.getParent();
        assertSame(root, top.getParent());
        assertEquals(Gravity.CENTER_VERTICAL, top.getGravity() & Gravity.VERTICAL_GRAVITY_MASK);  // LinearLayout adds START
        assertEquals(3, top.getChildCount());
        LinearLayout lr = (LinearLayout) a.langSpin.getParent();
        assertSame(root, lr.getParent());
        assertEquals(Gravity.CENTER_VERTICAL, lr.getGravity() & Gravity.VERTICAL_GRAVITY_MASK);  // LinearLayout adds START
        assertEquals(LinearLayout.HORIZONTAL, lr.getOrientation());
        assertEquals(3, lr.getChildCount());                       // label, spinner, calibration button
        assertEquals("Language:", ((TextView) lr.getChildAt(0)).getText().toString());
        assertSame(root, a.status.getParent());
        LinearLayout ctl = (LinearLayout) a.playBtn.getParent();
        assertSame(root, ctl.getParent());
        assertSame(ctl, a.posLabel.getParent());
        assertEquals(3, ctl.getChildCount());
        List<TextView> tvs = new ArrayList<>();
        UiTest.collect(root, TextView.class, tvs);
        boolean speedLabel = false;
        for (TextView t : tvs) {
            speedLabel |= t.getText().toString().equals("Speed:");
        }
        assertTrue(speedLabel);
        LinearLayout sp = (LinearLayout) UiTest.only(root, android.widget.SeekBar.class).getParent();
        assertEquals(2, sp.getChildCount());

        // the song list
        ListView list = UiTest.only(root, ListView.class);
        assertSame(a.adapter, list.getAdapter());
        SongIndex.Song one = new SongIndex.Song();      // the list is empty until the index loads
        one.n = 1;
        one.title = "Song 1";
        a.songs.add(one);
        assertEquals(sp(15), ((TextView) a.adapter.getView(0, null, null)).getTextSize(), 0.01f);

        // selected song, marks and the big tap button
        assertSame(root, a.selected.getParent());
        // Robolectric keeps no bold flag, but setTypeface(null, BOLD) installs the default-bold typeface (else null)
        assertSame(Typeface.defaultFromStyle(Typeface.BOLD), a.selected.getTypeface());
        assertNotSame(a.status.getTypeface(), a.selected.getTypeface());
        assertSame(root, a.marksView.getParent());
        assertSame(Typeface.MONOSPACE, a.marksView.getTypeface());
        assertSame(root, a.markBtn.getParent());
        assertEquals("TAP (full screen)", a.markBtn.getText().toString());
        assertEquals(sp(22), a.markBtn.getTextSize(), 0.01f);
        assertEquals(1.2f, ((LinearLayout.LayoutParams) a.markBtn.getLayoutParams()).weight, 1e-6f);

        // text(): size and colour
        assertEquals(sp(16), a.selected.getTextSize(), 0.01f);
        assertEquals(Color.BLACK, a.selected.getCurrentTextColor());
        assertEquals(sp(13), a.status.getTextSize(), 0.01f);
        assertEquals(Color.BLACK, a.status.getCurrentTextColor());
    }

    @Test
    public void savedLanguageIsSelectedInTheSpinner() {
        a = Fixtures.activity();
        a.getPreferences(android.content.Context.MODE_PRIVATE).edit().putString("lang", "X").commit();
        MainActivity b = Robolectric.buildActivity(MainActivity.class).create().get();
        assertEquals(2, b.langSpin.getSelectedItemPosition());
    }

    // --- lifecycle -----------------------------------------------------------------------------------

    @Test
    public void lifecycleCallsReachTheSuperClass() {
        List<String> ev = new ArrayList<>();
        Application.ActivityLifecycleCallbacks cb = new Application.ActivityLifecycleCallbacks() {
            public void onActivityCreated(Activity x, Bundle b) {
                ev.add("created");
            }

            public void onActivityStarted(Activity x) {
                // Intentionally empty: this lifecycle callback is not recorded.
            }

            public void onActivityResumed(Activity x) {
                // Intentionally empty: this lifecycle callback is not recorded.
            }

            public void onActivityPaused(Activity x) {
                ev.add("paused");
            }

            public void onActivityStopped(Activity x) {
                // Intentionally empty: this lifecycle callback is not recorded.
            }

            public void onActivitySaveInstanceState(Activity x, Bundle b) {
                // Intentionally empty: this lifecycle callback is not recorded.
            }

            public void onActivityDestroyed(Activity x) {
                ev.add("destroyed");
            }
        };
        Application app = RuntimeEnvironment.getApplication();
        app.registerActivityLifecycleCallbacks(cb);
        try {
            org.robolectric.android.controller.ActivityController<MainActivity> c =
                    Robolectric.buildActivity(MainActivity.class);
            c.create().start().resume();
            assertTrue(ev.contains("created"));
            assertFalse(ev.contains("paused"));
            c.pause();
            assertTrue(ev.contains("paused"));
            assertFalse(ev.contains("destroyed"));
            c.stop().destroy();
            assertTrue(ev.contains("destroyed"));
        } finally {
            app.unregisterActivityLifecycleCallbacks(cb);
        }
    }

    // --- keys ----------------------------------------------------------------------------------------

    Player fakePlayer(double heardSec) {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return heardSec * Fixtures.SR;
            }
        };
        a.player = p;
        return p;
    }

    static KeyEvent key(int code, int repeat) {
        long t = SystemClock.uptimeMillis();
        return new KeyEvent(t, t, KeyEvent.ACTION_DOWN, code, repeat);
    }

    @Test
    public void volumeKeyWithoutPlayerOrCalibrationIsConsumedQuietly() {
        a = Fixtures.activity();
        assertNull(a.cal);
        assertNull(a.player);
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_UP, key(KeyEvent.KEYCODE_VOLUME_UP, 0)));
        assertTrue(a.markTimes.isEmpty());
    }

    @Test
    public void aHeldVolumeKeyIsNotATapEvenAtAnotherPosition() {
        a = Fixtures.activity();
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        fakePlayer(2.0);
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_DOWN, key(KeyEvent.KEYCODE_VOLUME_DOWN, 0)));
        assertEquals(1, a.markTimes.size());
        fakePlayer(5.0);
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_DOWN, key(KeyEvent.KEYCODE_VOLUME_DOWN, 1)));
        assertEquals(1, a.markTimes.size());
        fakePlayer(5.0);
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_DOWN, key(KeyEvent.KEYCODE_VOLUME_DOWN, 0)));
        assertEquals(2, a.markTimes.size());
    }

    @Test
    public void duringACalibrationAPlayingPieceIsTappedNotRestarted() {
        a = Fixtures.activity();
        CalibrationFlow.cached = CalibrationFlowTest.material();
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        a.markTimes.clear();
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        fakePlayer(2.0);
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_VOLUME_UP, key(KeyEvent.KEYCODE_VOLUME_UP, 0)));
        assertEquals(1, a.markTimes.size());
        assertEquals(2.0, a.markTimes.get(0), 1e-9);
        a.player = null;
    }

    @Test
    public void otherKeysGoToTheSuperClass() {
        a = Fixtures.activity();
        // Activity.onKeyDown handles BACK (returns true); the volume branch is not taken
        assertTrue(a.onKeyDown(KeyEvent.KEYCODE_BACK, key(KeyEvent.KEYCODE_BACK, 0)));
        assertFalse(a.onKeyDown(KeyEvent.KEYCODE_A, key(KeyEvent.KEYCODE_A, 0)));
    }

    // --- the song list and the languages ---------------------------------------------------------------

    static class Counter extends DataSetObserver {
        int n;

        @Override
        public void onChanged() {
            n++;
        }
    }

    @Test
    public void setIndexKeepsTheLastSongAndReadsTheLanguageIndex() throws Exception {
        a = Fixtures.activity();
        String json = Fixtures.index("H",
                Fixtures.entry("H", 499, "499. Last", 5, null, null),
                Fixtures.entry("H", 500, "500. Narration", 1, null, null));
        write(a.indexFile("H"), json);
        Counter c = new Counter();
        a.adapter.registerDataSetObserver(c);
        a.setIndex(json);
        assertEquals(1, a.songs.size());
        assertEquals(499, a.songs.get(0).n);
        assertEquals("499. Last", a.titles.get(499));       // loadLangIndex ran
        assertEquals(1, c.n);                               // the list view is told
    }

    @Test
    public void setLangTellsTheListAndHintsWhenAnyDownloadIsMissing() throws Exception {
        a = Fixtures.activity();
        Counter c = new Counter();
        a.adapter.registerDataSetObserver(c);

        write(a.indexFile("E"), Fixtures.index("E", Fixtures.entry("E", 1, "1. One", 10, null, null)));
        a.say("before");
        Fixtures.idle();
        a.setLang("E");                                      // index there: the texts are fetched on demand
        assertEquals(1, c.n);
        Fixtures.idle();
        assertEquals("before", a.status.getText().toString());

        a.say("before");
        Fixtures.idle();
        a.setLang("X");                                      // index missing
        Fixtures.idle();
        assertTrue(a.status.getText().toString().startsWith("Press Download to fetch the German"));
        assertEquals(2, c.n);
    }

    @Test
    public void loadLangIndexIsQuietWithoutAFileAndSkipsForeignUrls() throws Exception {
        a = Fixtures.activity();
        a.say("before");
        Fixtures.idle();
        a.loadLangIndex();                                   // no index file: nothing to read, nothing to report
        Fixtures.idle();
        assertEquals("before", a.status.getText().toString());

        write(a.indexFile("H"), Fixtures.index("H",
                Fixtures.entry("H", 1, "1. Egy", 10, null, null),
                new JSONObject().put("title", "x").put("file", new JSONObject().put("url", "https://cdn.test/no.mp3")),
                Fixtures.entry("H", 3, "3. Három", 10, null, null)));
        a.loadLangIndex();
        Fixtures.idle();
        assertEquals("before", a.status.getText().toString());   // the foreign url was skipped, not an error
        assertEquals("1. Egy", a.titles.get(1));
        assertEquals("3. Három", a.titles.get(3));
    }

    // --- reloading the lyrics --------------------------------------------------------------------------

    @Test
    public void reloadTextWithoutASongStartsNoWorker() throws Exception {
        a = Fixtures.activity();
        List<Throwable> errs = new ArrayList<>();
        Thread.UncaughtExceptionHandler old = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((t, e) -> errs.add(e));
        try {
            a.current = null;
            a.reloadText();
            Fixtures.settle(300);
        } finally {
            Thread.setDefaultUncaughtExceptionHandler(old);
        }
        assertTrue(errs.toString(), errs.isEmpty());
    }

    /** The text cache of song 1 in language `lg` with the one line "First" (pid 11). */
    private void makeText(String lg) throws Exception {
        WebText.write(a.getFilesDir(), lg, 1, 1001, "https://www.jw.org/test", Map.of(11L, "First"));
    }

    @Test
    public void settingTheLanguageReloadsTheTextOfTheOpenSong() throws Exception {
        a = Fixtures.activity();
        makeText("E");
        a.current = IndexTest.song(1, 1, "");
        a.curText = new java.util.HashMap<>();
        a.setLang("E");
        Fixtures.await(() -> !a.curText.isEmpty());
        assertEquals("First", a.curText.get(11L));
    }

    @Test
    public void aLateAnswerIsDroppedWhenTheLanguageOrSongChangedMeanwhile() throws Exception {
        a = Fixtures.activity();
        makeText("H");

        // the language changes while the worker loads: the looper only runs after the change
        a.current = IndexTest.song(1, 1, "");
        a.shownCue = 5;
        a.reloadText();
        a.lang = "E";
        Fixtures.settle(400);
        assertTrue(a.curText.isEmpty());
        assertEquals(5, a.shownCue);

        // the same for a language that stays but a song that changes
        a.lang = "H";
        a.reloadText();
        a.current = IndexTest.song(2, 1, "");
        Fixtures.settle(400);
        assertTrue(a.curText.isEmpty());
        assertEquals(5, a.shownCue);

        // and the unchanged case does deliver
        a.current = IndexTest.song(1, 1, "");
        a.reloadText();
        Fixtures.await(() -> !a.curText.isEmpty());
        Map<Long, String> m = a.curText;
        assertEquals("First", m.get(11L));
        assertEquals(-2, a.shownCue);
    }
}
