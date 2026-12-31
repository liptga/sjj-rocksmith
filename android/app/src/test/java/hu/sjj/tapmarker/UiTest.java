package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.AlertDialog;
import android.content.DialogInterface;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ListView;
import android.widget.SeekBar;

import org.junit.After;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;
import org.robolectric.shadows.ShadowMediaCodec;
import org.robolectric.shadows.ShadowMediaExtractor;
import org.robolectric.shadows.util.DataSource;

import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;

/** The two screens: building, buttons, opening a song, touch handling and drawing of the tap view. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class UiTest {
    MainActivity a;

    @Before
    public void setUp() {
        ShadowMediaCodec.addDecoder("test.dec", new ShadowMediaCodec.CodecConfig(1 << 16, 1 << 16,
                (in, out) -> out.put(in)));
        a = Fixtures.activity();
    }

    @After
    public void tearDown() {
        ShadowMediaCodec.clearCodecs();
        ShadowMediaExtractor.reset();
    }

    static <T extends View> void collect(View v, Class<T> type, List<T> out) {
        if (type.isInstance(v)) {
            out.add(type.cast(v));
        }
        if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            for (int i = 0; i < g.getChildCount(); i++) {
                collect(g.getChildAt(i), type, out);
            }
        }
    }

    static SeekBar.OnSeekBarChangeListener listener(SeekBar bar) {
        return shadowOf(bar).getOnSeekBarChangeListener();
    }

    static Button button(View root, String text) {
        List<Button> l = new ArrayList<>();
        collect(root, Button.class, l);
        for (Button b : l) {
            if (b.getText().toString().equals(text)) {
                return b;
            }
        }
        throw new AssertionError("no button " + text);
    }

    static <T extends View> T only(View root, Class<T> type) {
        List<T> l = new ArrayList<>();
        collect(root, type, l);
        assertEquals(1, l.size());
        return l.get(0);
    }

    void click(View root, String text) {
        Button b = button(root, text);
        assertTrue(b.isEnabled());
        b.performClick();
    }

    /** A downloaded song whose "mp3" is `n` mono samples of PCM for the shadow codec. */
    SongIndex.Song downloaded(int n, int number) throws Exception {
        SongIndex.Song s = IndexTest.song(number, 1, "");
        a.songs.add(s);
        File f = a.file(s);
        Files.write(f.toPath(), new byte[]{0});
        ByteBuffer b = ByteBuffer.allocate(n * 2).order(ByteOrder.nativeOrder());
        for (int i = 0; i < n; i++) {
            b.putShort((short) (8000 * Math.sin(2 * Math.PI * 440 * i / Fixtures.SR)));
        }
        android.media.MediaFormat fmt = android.media.MediaFormat.createAudioFormat("audio/mpeg", Fixtures.SR, 1);
        ShadowMediaExtractor.addTrack(DataSource.toDataSource(f.getAbsolutePath()), fmt, b.array());
        return s;
    }

    // --- main screen ---------------------------------------------------------------------------------

    @Test
    public void mainScreenStartsWithNothingSelected() {
        assertEquals("(no song selected)", a.selected.getText().toString());
        assertFalse(a.playBtn.isEnabled());
        assertFalse(a.markBtn.isEnabled());
        assertEquals("00:00.000", a.posLabel.getText().toString());
        assertEquals(3, a.langSpin.getAdapter().getCount());
    }

    @Test
    public void speedBarSetsThePlaybackSpeed() {
        SeekBar bar = only(a.rootView, SeekBar.class);
        assertEquals(18, bar.getMax());
        assertEquals(1f, a.speed, 1e-6);
        bar.setProgress(0);
        assertEquals(0.1f, a.speed, 1e-6);
        assertEquals("Speed: 0.10", a.status.getText().toString().replace(',', '.'));
        bar.setProgress(9);
        assertEquals(0.55f, a.speed, 1e-6);
        SeekBar.OnSeekBarChangeListener l = listener(bar);
        l.onStartTrackingTouch(bar);
        l.onStopTrackingTouch(bar);
    }

    @Test
    public void playAndSaveButtonsWork() throws Exception {
        SongIndex.Song s = IndexTest.song(1, 1, "");
        a.current = s;
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        a.playBtn.setEnabled(true);
        a.playBtn.performClick();
        assertNotNull(a.player);
        a.playBtn.performClick();
        assertNull(a.player);
        a.markTimes.add(1.0);
        click(a.rootView, "Save");
        assertTrue(a.marksFile(s).exists());
    }

    @Test
    public void tapButtonOpensTheTapScreen() {
        a.markBtn.setEnabled(true);
        a.markBtn.performClick();
        assertTrue(a.inTapScreen);
        assertNotNull(a.tapView);
    }

    @Test
    public void topButtonsExist() {
        assertEquals("Download", a.downloadBtn.getText().toString());
        button(a.rootView, "Tap files zip");
        button(a.rootView, "Import (zip)");
    }

    @Test
    public void tappingAListRowOpensTheSong() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        a.adapter.notifyDataSetChanged();
        ListView list = only(a.rootView, ListView.class);
        list.getOnItemClickListener().onItemClick(list, null, 0, 0);
        assertTrue(a.selected.getText().toString().startsWith("Loading: 3. Song 3"));
        Fixtures.await(() -> a.current == s);
        assertEquals("Ready: 3. Song 3", a.selected.getText().toString());
        assertTrue(a.playBtn.isEnabled());
        assertTrue(a.markBtn.isEnabled());
        assertEquals(Fixtures.SR / 2, a.pcm.length);
        assertEquals(Fixtures.SR, a.sampleRate);
        assertNotNull(a.spec);
        assertTrue(a.spec.frames > 0);
        assertNull(ShadowAlertDialog.getLatestAlertDialog());       // no taps yet: nothing to resume
    }

    @Test
    public void openingASongWithTapsOffersToResume() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        Files.write(a.marksFile(s).toPath(), "  1  00:01.000  (1.000 s)\n".getBytes(StandardCharsets.UTF_8));
        a.select(s);
        Fixtures.await(() -> a.current == s);
        AlertDialog d = ShadowAlertDialog.getLatestAlertDialog();
        assertNotNull(d);
        assertEquals("Song 3: 1 taps", shadowOf(d).getTitle().toString());
        assertEquals(1, a.markTimes.size());
    }

    @Test
    public void openingASongLoadsItsLyricsAndMarkers() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        a.cues.put(3, new ArrayList<>());
        a.select(s);
        Fixtures.await(() -> a.current == s);
        assertTrue(a.curCues.isEmpty());
        SongIndex.Cue c = new SongIndex.Cue();
        a.cues.get(3).add(c);
        a.select(s);
        Fixtures.await(() -> a.curCues.size() == 1);
    }

    @Test
    public void aLanguageChangeWhileLoadingReloadsTheText() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        a.select(s);
        Fixtures.pause(500);                  // the worker has captured the language and is done
        a.lang = "E";
        Fixtures.await(() -> a.current == s);
        Fixtures.pause(300);
        Fixtures.idle();
        assertEquals(-2, a.shownCue);
    }

    @Test
    public void anUndecodableFileIsReported() throws Exception {
        SongIndex.Song s = IndexTest.song(5, 1, "");
        a.songs.add(s);
        Files.write(a.file(s).toPath(), new byte[]{0});
        a.select(s);
        Fixtures.await(() -> a.selected.getText().toString().startsWith("Could not open"));
        assertNull(a.current);
    }

    // --- mutation step 197: select ---------------------------------------------------------------------

    @Test
    public void selectingASongStopsThePlayerSavesItsTapsAndDisablesTheButtons() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        SongIndex.Song prev = IndexTest.song(4, 1, "");
        a.songs.add(prev);
        a.current = prev;
        a.sampleRate = Fixtures.SR;
        a.markTimes.add(1.5);
        a.dirty = true;
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.player = p;
        a.playBtn.setEnabled(true);
        a.markBtn.setEnabled(true);
        a.select(s);
        assertNull(a.player);
        assertFalse(p.running);
        assertTrue(a.marksFile(prev).exists());                     // the previous song's taps were written
        assertFalse(a.playBtn.isEnabled());
        assertFalse(a.markBtn.isEnabled());
        Fixtures.await(() -> a.current == s);
        assertTrue(a.playBtn.isEnabled());
    }

    @Test
    public void aSongWithoutMarkersGetsAnEmptyCueList() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        a.cues.clear();
        a.select(s);
        Fixtures.await(() -> a.current == s);
        assertNotNull(a.curCues);
        assertTrue(a.curCues.isEmpty());
    }

    /** The text cache of song 3 in language `lg` with the one line `text` (pid 1). */
    void textDb(String lg, String text) throws Exception {
        WebText.write(a.getFilesDir(), lg, 3, 1003, "https://www.jw.org/test", java.util.Map.of(1L, text));
    }

    @Test
    public void theTextIsReloadedOnlyWhenTheLanguageChangedWhileLoading() throws Exception {
        SongIndex.Song s = downloaded(Fixtures.SR / 2, 3);
        textDb("H", "Hungarian");
        textDb("E", "English");
        a.select(s);
        Fixtures.pause(700);                                          // the worker is done; its result waits in the queue
        a.lang = "E";
        Fixtures.await(() -> a.current == s);
        Fixtures.await(() -> "English".equals(a.curText.get(1L)));

        // no language change: the text read by the worker stays, even if the database changed meanwhile
        a.lang = "H";
        a.select(s);
        Fixtures.pause(700);
        textDb("H", "Changed");
        Fixtures.idle();                                            // the worker's result is applied now
        Fixtures.pause(400);
        Fixtures.idle();
        assertEquals("Hungarian", a.curText.get(1L));
    }

    // --- tap screen ------------------------------------------------------------------------------------

    @Test
    public void tapScreenIsBuiltOnceAndUsesTheWholeWindow() {
        a.showTapScreen();
        android.widget.FrameLayout first = a.tapScreen;
        assertTrue(a.inTapScreen);
        a.showMain();
        assertFalse(a.inTapScreen);
        a.showTapScreen();
        assertTrue(first == a.tapScreen);
    }

    @Test
    public void backLeavesTheTapScreenFirst() {
        a.showTapScreen();
        a.onBackPressed();
        assertFalse(a.inTapScreen);
        assertFalse(a.isFinishing());
        a.onBackPressed();
        assertTrue(a.isFinishing());
    }

    @Test
    public void backButtonOfTheTapScreen() {
        a.showTapScreen();
        click(a.tapScreen, "◀ Back");
        assertFalse(a.inTapScreen);
    }

    @Test
    public void tapScreenButtonsDriveThePlayerAndTheEditing() throws Exception {
        SongIndex.Song s = IndexTest.song(1, 1, "");
        a.current = s;
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        View t = a.tapScreen;
        click(t, "Play");
        assertNotNull(a.player);
        click(t, "Continue");                                        // ignored while playing
        click(t, "Stop");
        assertNull(a.player);

        click(t, "Click: on");
        assertFalse(a.clickOn);
        click(t, "Click: off");
        assertTrue(a.clickOn);

        a.markTimes.clear();
        a.markTimes.add(3.0);
        a.markTimes.add(6.0);
        a.marksChanged();
        click(t, "Continue");
        assertNotNull(a.player);
        a.stopPlayer();

        a.viewPos = 3;
        click(t, "⏭");
        assertEquals(6, a.viewPos, 0);
        click(t, "⏮");
        assertEquals(3, a.viewPos, 0);

        click(t, "+10");
        assertEquals(3.01, a.markTimes.get(0), 1e-9);
        click(t, "+50");
        assertEquals(3.06, a.markTimes.get(0), 1e-9);
        click(t, "−10");
        click(t, "−50");
        assertEquals(3.0, a.markTimes.get(0), 1e-9);

        click(t, "Scope: this");
        assertEquals(1, a.scope);
        click(t, "Scope: this+next");
        click(t, "Scope: all");
        assertEquals(0, a.scope);
        click(t, "Delete");
        assertEquals(1, a.markTimes.size());

        click(t, "Start over");
        ShadowAlertDialog.getLatestAlertDialog().getButton(DialogInterface.BUTTON_POSITIVE).performClick();
        Fixtures.idle();
        assertTrue(a.markTimes.isEmpty());
        a.stopPlayer();
        click(t, "Save");
    }

    @Test
    public void tapScreenSaveClickLabelAndContinueWhilePlaying() {
        a.current = IndexTest.song(1, 1, "");
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.markTimes.clear();
        a.markTimes.add(3.0);
        a.markTimes.add(6.0);
        a.showTapScreen();
        View t = a.tapScreen;

        org.robolectric.shadows.ShadowToast.reset();
        click(t, "Save");                                            // a manual save toasts the tap count
        assertEquals("2 taps saved.", org.robolectric.shadows.ShadowToast.getTextOfLatestToast());

        assertEquals("Click: on", a.clickBtn.getText().toString());
        click(t, "Click: on");
        assertEquals("Click: off", a.clickBtn.getText().toString());
        click(t, "Click: off");
        assertEquals("Click: on", a.clickBtn.getText().toString());

        click(t, "Play");
        Player p = a.player;
        assertNotNull(p);
        double before = a.viewPos;
        click(t, "Continue");                                        // does nothing while a player runs
        assertTrue(p == a.player);
        assertEquals(before, a.viewPos, 0);                          // not even the jump to the last tap - 2 s (= 4.0)
        a.stopPlayer();
    }

    @Test
    public void showMainRestoresTheSystemBarsTheContentAndTheButtonLabels() {
        a.showTapScreen();
        a.getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN);
        a.tapPlayBtn.setText("stale");
        a.playBtn.setText("stale");
        assertNull(a.rootView.getParent());
        a.showMain();
        assertEquals(0, a.getWindow().getDecorView().getSystemUiVisibility());
        assertNotNull(a.rootView.getParent());
        assertEquals("Play", a.playBtn.getText().toString());
        assertEquals("Play", a.tapPlayBtn.getText().toString());
    }

    @Test
    public void progressBarSeeksAndResumesPlaying() {
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        listener(a.progress).onProgressChanged(a.progress, 5000, false);
        assertEquals(0, a.viewPos, 0);
        listener(a.progress).onProgressChanged(a.progress, 5000, true);
        assertEquals(10, a.viewPos, 1e-9);

        listener(a.progress).onStartTrackingTouch(a.progress);
        assertTrue(a.seeking);
        assertFalse(a.seekWasPlaying);
        listener(a.progress).onStopTrackingTouch(a.progress);
        assertFalse(a.seeking);
        assertNull(a.player);

        a.startPlay();
        listener(a.progress).onStartTrackingTouch(a.progress);
        assertTrue(a.seekWasPlaying);
        assertNull(a.player);
        listener(a.progress).onStopTrackingTouch(a.progress);
        assertNotNull(a.player);
        a.stopPlayer();
    }

    @Test
    public void pausingOrClosingStopsThePlayer() {
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        a.startPlay();
        a.onPause();
        assertNull(a.player);
        a.startPlay();
        a.onDestroy();
        assertNull(a.player);
    }

    // --- the tap view --------------------------------------------------------------------------------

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

    MotionEvent ev(int action, float x) {
        long t = SystemClock.uptimeMillis();
        return MotionEvent.obtain(t, t, action, x, 10, 0);
    }

    @Test
    public void draggingScrollsTheSongWhileStopped() {
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        a.tapView.layout(0, 0, 600, 400);
        a.viewPos = 5;
        assertTrue(a.tapView.onTouchEvent(ev(MotionEvent.ACTION_DOWN, 300)));
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_MOVE, 200));        // 100 px = 1 s at 100 px/s
        assertEquals(6, a.viewPos, 1e-6);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_MOVE, 5000));
        assertEquals(0, a.viewPos, 1e-9);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_MOVE, -50000));
        assertEquals(20, a.viewPos, 1e-9);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_UP, 0));
    }

    @Test
    public void draggingIsIgnoredBeforeTheFirstLayout() {
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        a.viewPos = 0.5;
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_DOWN, 300));
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_MOVE, 100));
        assertEquals(0.5, a.viewPos, 0);
    }

    @Test
    public void onlyAMoveDragsAndTheTapViewPaintsAreSet() {
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        a.tapView.layout(0, 0, 600, 400);
        a.viewPos = 5;
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_DOWN, 300));
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_UP, 100));          // a lift is not a drag
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_CANCEL, 100));
        assertEquals(5, a.viewPos, 0);

        TapView v = a.tapView;
        assertTrue(v.paint.isFilterBitmap());
        assertEquals(android.graphics.Color.rgb(0, 255, 0), v.nowLine.getColor());
        assertEquals(a.dp(2), v.nowLine.getStrokeWidth(), 1e-6);
        assertEquals(android.graphics.Color.argb(150, 255, 255, 255), v.markLine.getColor());
        assertEquals(2, v.markLine.getStrokeWidth(), 1e-6);
        assertEquals(android.graphics.Color.YELLOW, v.selLine.getColor());
        assertEquals(a.dp(3), v.selLine.getStrokeWidth(), 1e-6);
        assertEquals(android.graphics.Color.WHITE, v.label.getColor());
        assertEquals(a.dp(18), v.label.getTextSize(), 1e-6);
        assertTrue(v.label.isAntiAlias());
    }

    @Test
    public void everyFingerDownTapsWhilePlaying() {
        a.pcm = new short[Fixtures.SR * 20];
        a.sampleRate = Fixtures.SR;
        a.showTapScreen();
        fakePlayer(2.0);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_DOWN, 10));
        assertEquals(1, a.markTimes.size());
        fakePlayer(3.0);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_POINTER_DOWN, 10));
        assertEquals(2, a.markTimes.size());
        fakePlayer(4.0);
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_MOVE, 10));
        a.tapView.onTouchEvent(ev(MotionEvent.ACTION_UP, 10));
        assertEquals(2, a.markTimes.size());
    }

    Bitmap draw(int w, int h) {
        a.tapView.layout(0, 0, w, h);
        Bitmap bm = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        a.tapView.draw(new Canvas(bm));
        return bm;
    }

    @Test
    public void drawingWithoutASongShowsOnlyTheLines() {
        a.showTapScreen();
        draw(600, 400);
        assertNull(a.tapView.bmp);
    }

    @Test
    public void drawingShowsTheSpectrogramTapsAndTheSelection() {
        a.pcm = Fixtures.sine(440, 2);
        a.sampleRate = Fixtures.SR;
        a.spec = Spectrogram.spectrogram(a.pcm, Fixtures.SR);
        a.showTapScreen();
        a.markTimes.add(0.5);
        a.markTimes.add(1.0);
        a.markTimes.add(30.0);                    // far outside the window
        a.marksChanged();
        a.viewPos = 1.0;
        draw(600, 400);
        assertEquals(300, a.tapView.bw);
        assertNotNull(a.tapView.bmp);
        a.viewPos = 0;                            // left of the song: black columns
        draw(600, 400);
        a.viewPos = 1.99;                         // past its end on the right
        draw(600, 400);
        draw(800, 400);                           // another width: the bitmap is rebuilt
        assertEquals(400, a.tapView.bw);
    }

    @Test
    public void drawingWhilePlayingFollowsThePlayer() {
        a.pcm = Fixtures.sine(440, 2);
        a.sampleRate = Fixtures.SR;
        a.spec = Spectrogram.spectrogram(a.pcm, Fixtures.SR);
        a.showTapScreen();
        fakePlayer(0.75);
        draw(600, 400);
        assertEquals(0.75, a.viewPos, 1e-9);
        a.player.running = false;
        a.viewPos = 0.1;
        draw(600, 400);
        assertEquals(0.1, a.viewPos, 1e-9);
        a.player = null;
    }

    @Test
    public void drawingASpectrogramWithoutFrames() {
        a.pcm = new short[100];
        a.sampleRate = Fixtures.SR;
        a.spec = Spectrogram.spectrogram(a.pcm, Fixtures.SR);
        a.showTapScreen();
        draw(600, 400);
        assertNull(a.tapView.bmp);
    }
}
