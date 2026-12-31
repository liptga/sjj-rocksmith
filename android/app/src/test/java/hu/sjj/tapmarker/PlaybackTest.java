package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioTimestamp;
import android.media.AudioTrack;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;

/** The player thread, its position bookkeeping, the play controls, the clock and the lyrics lines. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class PlaybackTest {
    MainActivity a;

    @Before
    public void setUp() {
        a = Fixtures.activity();
        a.sampleRate = Fixtures.SR;
        a.pcm = new short[Fixtures.SR * 2];
        a.current = IndexTest.song(1, 1, "");
    }

    /** Runs a player thread to its end and returns it. */
    Player runToEnd(short[] data, double startPos) throws Exception {
        Player p = new Player(a, data, Fixtures.SR, startPos);
        a.player = p;
        p.start();
        p.join(20000);
        assertFalse(p.isAlive());
        Fixtures.idle();
        return p;
    }

    static AudioTrack fakeTrack(boolean stamp, long frames, long nano, int head, boolean fail) {
        return new AudioTrack(new AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).build(),
                new AudioFormat.Builder().setSampleRate(Fixtures.SR).setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build(),
                4096, AudioTrack.MODE_STREAM, 0) {
            @Override
            public boolean getTimestamp(AudioTimestamp ts) {
                if (fail) {
                    throw new IllegalStateException("no track");
                }
                ts.framePosition = frames;
                ts.nanoTime = nano;
                return stamp;
            }

            @Override
            public int getPlaybackHeadPosition() {
                return head;
            }
        };
    }

    // --- the thread ---------------------------------------------------------------------------------

    @Test
    public void reachingTheEndResetsThePositionAndTheButton() throws Exception {
        a.viewPos = 1;
        Player p = runToEnd(new short[1500], 0);
        assertNull(a.player);
        assertEquals(0, a.viewPos, 0);
        assertEquals("Play", a.playBtn.getText().toString());
        assertFalse(p.running);
        assertTrue(p.blocks.size() >= 5);
        assertEquals(0, p.blocks.get(0)[0], 0);
        assertEquals(256, p.blocks.get(1)[0], 0);
        assertEquals(1.0, p.blocks.get(0)[2], 0);
    }

    @Test
    public void aStoppedPlayerLeavesTheLoopAtOnce() throws Exception {
        Player p = new Player(a, new short[100000], Fixtures.SR, 0);
        p.running = false;
        a.player = p;
        p.start();
        p.join(20000);
        assertEquals(0, p.blocks.size());
        Fixtures.idle();
        assertNull(a.player);
    }

    @Test
    public void playsAtTheChosenSpeedFromTheStartPosition() throws Exception {
        a.speed = 0.5f;
        Player p = runToEnd(new short[2000], 1000);
        assertEquals(1000, p.blocks.get(0)[1], 0);
        assertEquals(0.5, p.blocks.get(0)[2], 0);
        assertEquals(1128, p.blocks.get(1)[1], 0);
    }

    @Test
    public void clicksSoundAtEarlierTaps() throws Exception {
        a.clickAt = new double[]{100, 700};
        a.clickOn = true;
        Player p = runToEnd(new short[1500], 0);
        assertTrue(p.blocks.size() > 3);
    }

    @Test
    public void clicksCanBeSwitchedOff() throws Exception {
        a.clickAt = new double[]{100};
        a.clickOn = false;
        Player p = runToEnd(new short[1000], 0);
        assertNull(a.player);
        assertTrue(p.blocks.size() > 0);
    }

    @Test
    public void onlyTheNewestBlocksAreKept() throws Exception {
        Player p = runToEnd(new short[300000], 0);
        assertEquals(1024, p.blocks.size());
        assertTrue(p.blocks.get(0)[0] > 0);
    }

    // --- position ----------------------------------------------------------------------------------

    Player withBlocks(AudioTrack t) {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0);
        p.track = t;
        p.blocks.add(new double[]{0, 1000, 1.0});
        p.blocks.add(new double[]{512, 5000, 0.5});
        return p;
    }

    @Test
    public void heardUsesTheTimestampOfTheTrack() {
        Player p = withBlocks(fakeTrack(true, 600, 5_000_000_000L, 0, false));
        assertEquals(5000 + 88 * 0.5, p.heard(5_000_000_000L), 1e-9);
        // 10 ms later: 441 frames more
        assertEquals(5000 + (600 + 441 - 512) * 0.5, p.heard(5_010_000_000L), 1e-6);
    }

    @Test
    public void heardFallsBackToThePlaybackHead() {
        Player p = withBlocks(fakeTrack(false, 0, 0, 100, false));
        assertEquals(1100, p.heard(0), 1e-9);
    }

    @Test
    public void heardIsZeroWithoutATrackOrBlocksOrOnAnError() {
        Player none = new Player(a, a.pcm, Fixtures.SR, 0);
        assertEquals(0, none.heard(1), 0);
        Player empty = new Player(a, a.pcm, Fixtures.SR, 0);
        empty.track = fakeTrack(true, 10, 0, 0, false);
        assertEquals(0, empty.heard(0), 0);
        assertEquals(0, withBlocks(fakeTrack(true, 0, 0, 0, true)).heard(0), 0);
    }

    @Test
    public void heardNeverGoesNegative() {
        Player p = withBlocks(fakeTrack(false, 0, 0, 0, false));
        p.blocks.set(0, new double[]{200, 10, 1.0});
        assertEquals(0, p.heard(0), 0);          // before the first block
    }

    // --- controls -----------------------------------------------------------------------------------

    @Test
    public void startPlayNeedsAnAudioBuffer() {
        a.pcm = null;
        a.startPlay();
        assertNull(a.player);
    }

    @Test
    public void startPlayRestartsFromTheBeginningNearTheEnd() {
        a.viewPos = a.duration() - 0.1;
        a.startPlay();
        assertNotNull(a.player);
        assertEquals(0, a.player.startPos, 0);
        assertEquals("Stop", a.playBtn.getText().toString());
        Player first = a.player;
        a.startPlay();                              // already playing
        assertTrue(first == a.player);
        a.stopPlayer();
        assertNull(a.player);
        assertEquals("Play", a.playBtn.getText().toString());
    }

    @Test
    public void startPlayRestartsExactlyThreeTenthsBeforeTheEndAndForgetsOldRunTaps() {
        a.viewPos = a.duration() - 0.3;
        a.runTapUptimes.add(5L);
        a.runTapTimes.add(1.0);
        a.startPlay();
        assertEquals(0, a.player.startPos, 0);
        assertTrue(a.runTapUptimes.isEmpty());
        assertTrue(a.runTapTimes.isEmpty());
        a.stopPlayer();
    }

    @Test
    public void startPlayStartsWhereTheLineIs() {
        a.viewPos = 0.7;
        a.startPlay();
        assertEquals(0.7 * Fixtures.SR, a.player.startPos, 1e-6);
        a.stopPlayer();
    }

    @Test
    public void togglePlayStartsAndStops() {
        a.togglePlay();
        assertNotNull(a.player);
        a.togglePlay();
        assertNull(a.player);
    }

    @Test
    public void stopRemembersTheHeardPositionAndSavesTheTaps() throws Exception {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return 1.5 * Fixtures.SR;
            }
        };
        a.player = p;
        a.markTimes.add(1.0);
        a.dirty = true;
        a.stopPlayer();
        assertEquals(1.5, a.viewPos, 1e-9);
        assertFalse(p.running);
        assertTrue(a.marksFile(a.current).exists());
    }

    @Test
    public void onPlayerEndedIgnoresAPlayerThatIsNotCurrent() {
        Player other = new Player(a, a.pcm, Fixtures.SR, 0);
        Player mine = new Player(a, a.pcm, Fixtures.SR, 0);
        a.player = mine;
        a.viewPos = 3;
        a.onPlayerEnded(other, true);
        assertTrue(a.player == mine);
        a.onPlayerEnded(mine, false);
        assertNull(a.player);
        assertEquals(3, a.viewPos, 0);
        a.player = mine;
        a.onPlayerEnded(mine, true);
        assertEquals(0, a.viewPos, 0);
    }

    @Test
    public void aFinishedPlayerRelabelsTheButtonAndSavesTheTapsOutsideACalibration() throws Exception {
        Player p = new Player(a, a.pcm, Fixtures.SR, 0);
        a.player = p;
        a.playBtn.setText("Stop");
        a.markTimes.add(1.0);
        a.dirty = true;
        assertFalse(a.marksFile(a.current).exists());
        a.onPlayerEnded(p, false);
        assertEquals("Play", a.playBtn.getText().toString());
        assertTrue(a.marksFile(a.current).exists());
    }

    @Test
    public void setPlayLabelRefreshesTheCalibrationScreen() throws Exception {
        CalibrationFlow.cached = CalibrationFlowTest.material();
        CalibrationFlow.decoder = Mp3Decoder::decode;
        a.startCalibration(null, null);
        Fixtures.await(() -> a.cal != null);
        a.cal.playBtn.setText("stale");
        a.player = null;
        a.setPlayLabel();
        assertFalse("stale".equals(a.cal.playBtn.getText().toString()));
        CalibrationFlow.cached = null;
    }

    @Test
    public void durationNeedsASong() {
        assertEquals(2.0, a.duration(), 1e-9);
        a.pcm = null;
        assertEquals(0, a.duration(), 0);
        a.pcm = new short[10];
        a.sampleRate = 0;
        assertEquals(0, a.duration(), 0);
    }

    @Test
    public void playLabelsFollowBothButtons() {
        a.showTapScreen();
        a.player = new Player(a, a.pcm, Fixtures.SR, 0);
        a.setPlayLabel();
        assertEquals("Stop", a.tapPlayBtn.getText().toString());
        a.player = null;
        a.setPlayLabel();
        assertEquals("Play", a.tapPlayBtn.getText().toString());
        a.playBtn = null;
        a.setPlayLabel();                           // no main screen button: no crash
    }

    // --- clock and lyrics ----------------------------------------------------------------------------

    @Test
    public void tickShowsThePositionAndMovesTheProgressBar() {
        a.showTapScreen();
        a.viewPos = 1.0;
        a.tick();
        assertEquals("00:01.000", a.posLabel.getText().toString());
        assertEquals(5000, a.progress.getProgress());
        a.seeking = true;
        a.viewPos = 2.0;
        a.tick();
        assertEquals(5000, a.progress.getProgress());     // being dragged: not touched
        a.seeking = false;
        a.pcm = null;
        a.viewPos = 0.5;
        a.tick();
        assertEquals(5000, a.progress.getProgress());     // no song: not touched
    }

    @Test
    public void tickFollowsTheRunningPlayer() {
        a.player = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return 0.5 * Fixtures.SR;
            }
        };
        a.tick();
        assertEquals(0.5, a.viewPos, 1e-9);
        a.player.running = false;
        a.viewPos = 9;
        a.tick();
        assertEquals(9, a.viewPos, 0);
        a.player = null;
    }

    @Test
    public void tickKeepsItselfScheduled() {
        a.tick();
        org.robolectric.shadows.ShadowLooper.idleMainLooper(250, java.util.concurrent.TimeUnit.MILLISECONDS);
        assertEquals("00:00.000", a.posLabel.getText().toString());
    }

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
    public void lyricsShowThePreviousCurrentAndNextLine() {
        a.showTapScreen();
        lyrics("one", "two", "three");
        a.viewPos = 25;
        a.updateLyrics();
        assertEquals("one", a.prevTv.getText().toString());
        assertEquals("two", a.curTv.getText().toString());
        assertEquals("three", a.nextTv.getText().toString());
        a.viewPos = 35;
        a.updateLyrics();
        assertEquals("two", a.prevTv.getText().toString());
        assertEquals("three", a.curTv.getText().toString());
        assertEquals("", a.nextTv.getText().toString());
    }

    @Test
    public void beforeTheFirstMarkerOnlyTheNextLineIsShown() {
        a.showTapScreen();
        lyrics("one", "two");
        a.viewPos = 3;
        a.updateLyrics();
        assertEquals("", a.prevTv.getText().toString());
        assertEquals("", a.curTv.getText().toString());
        assertEquals("one", a.nextTv.getText().toString());
        assertEquals(-1, a.shownCue);
    }

    @Test
    public void lyricsAreNotRedrawnForTheSameLine() {
        a.showTapScreen();
        lyrics("one", "two");
        a.viewPos = 12;
        a.updateLyrics();
        a.curText.put(100L, "changed");
        a.viewPos = 15;
        a.updateLyrics();
        assertEquals("one", a.curTv.getText().toString());
    }

    @Test
    public void withoutLyricsAHintIsShown() {
        a.showTapScreen();
        lyrics();
        a.updateLyrics();
        assertEquals("(no lyrics for this song: press Download)", a.curTv.getText().toString());
        lyrics("one");
        a.curText.clear();
        a.updateLyrics();
        assertEquals("(no lyrics for this song: press Download)", a.curTv.getText().toString());
    }

    @Test
    public void textWithoutCuesSaysTheMediaApiLacksTheSyncData() {
        a.showTapScreen();
        lyrics("one");
        a.curCues.clear();
        a.updateLyrics();
        assertEquals("(the media API has no paragraph sync data for this song)", a.curTv.getText().toString());
    }

    @Test
    public void updateLyricsWithoutTheTapScreenDoesNothing() {
        a.updateLyrics();
        assertEquals(-2, a.shownCue);
    }

    @Test
    public void cueTextOfAnUnknownParagraphIsEmpty() {
        lyrics("one");
        a.curText.clear();
        assertEquals("", a.cueText(0));
        assertEquals("", a.cueText(-1));
        assertEquals("", a.cueText(5));
    }

    @Test
    public void panelHeightFallsBackBeforeTheFirstLayout() {
        assertEquals(a.dp(MainActivity.PROGRESS_H_DP), a.panelHeight());
        a.showTapScreen();
        assertEquals(a.dp(MainActivity.PROGRESS_H_DP), a.panelHeight());
        a.bottomPanel.layout(0, 0, 500, 321);
        assertEquals(321, a.panelHeight());
    }
}
