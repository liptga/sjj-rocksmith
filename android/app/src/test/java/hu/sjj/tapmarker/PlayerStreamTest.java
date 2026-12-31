package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import android.media.AudioTrack;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** What the player thread writes to the AudioTrack (resampling, clicks, end) and how it handles the track. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34, shadows = CapturingAudioTrack.class)
public class PlayerStreamTest {
    MainActivity a;

    @Before
    public void setUp() {
        CapturingAudioTrack.reset();
        a = Fixtures.activity();
        a.sampleRate = Fixtures.SR;
        a.current = IndexTest.song(1, 1, "");
    }

    Player run(short[] data, double startPos) throws Exception {
        Player p = new Player(a, data, Fixtures.SR, startPos);
        a.player = p;
        p.start();
        p.join(20000);
        assertFalse(p.isAlive());
        Fixtures.idle();
        return p;
    }

    short[] written() {
        synchronized (CapturingAudioTrack.OUT) {
            List<Short> out = CapturingAudioTrack.OUT;
            short[] r = new short[out.size()];
            for (int i = 0; i < r.length; i++) {
                r[i] = out.get(i);
            }
            return r;
        }
    }

    /** Expected stream of silence with the click starting at output frame `start`. */
    static short[] silenceWithClick(int total, int start) {
        short[] e = new short[total];
        for (int j = start; j < total && j - start < Player.CLICK.length; j++) {
            e[j] = Player.CLICK[j - start];
        }
        return e;
    }

    static void assertStream(short[] expected, short[] actual) {
        assertEquals(expected.length, actual.length);
        for (int i = 0; i < expected.length; i++) {
            if (expected[i] != actual[i]) {
                throw new AssertionError("sample " + i + ": expected " + expected[i] + " but was " + actual[i]);
            }
        }
    }

    // --- resampling ----------------------------------------------------------------------------------

    @Test
    public void aRampIsResampledLinearlyAtHalfSpeedAndTheEndIsSilent() throws Exception {
        short[] data = new short[1000];
        for (int i = 0; i < data.length; i++) {
            data[i] = (short) (10 * i);
        }
        a.speed = 0.5f;
        a.clickOn = false;
        run(data, 100);
        short[] w = written();
        assertEquals(0, w.length % Player.BLOCK);
        for (int i = 0; i < w.length; i++) {
            double p = 100 + i * 0.5;
            short want = p >= 999 ? 0 : (short) (10 * p);
            assertEquals("sample " + i, want, w[i], 1);
        }
        assertTrue(w.length >= 2 * Player.BLOCK);
    }

    @Test
    public void thePositionAtTheLastSampleEndsThePlayAfterThatBlock() throws Exception {
        short[] data = new short[Player.BLOCK + 1];       // pos == n - 1 after the first block
        for (int i = 0; i < data.length; i++) {
            data[i] = (short) (i + 1);
        }
        Player p = run(data, 0);
        assertEquals(1, p.blocks.size());
        short[] w = written();
        assertEquals(Player.BLOCK, w.length);
        assertEquals(1, w[0]);
        assertEquals(Player.BLOCK, w[Player.BLOCK - 1]);
    }

    @Test
    public void samplesFromTheLastSourceSampleOnAreSilent() throws Exception {
        short[] data = new short[300];
        java.util.Arrays.fill(data, (short) 1000);
        run(data, 0);
        short[] w = written();
        assertEquals(2 * Player.BLOCK, w.length);
        for (int i = 0; i < w.length; i++) {
            assertEquals("sample " + i, i < 299 ? 1000 : 0, w[i]);
        }
    }

    // --- clicks --------------------------------------------------------------------------------------

    @Test
    public void aClickSoundsAtItsFrameAndIsPlayedToTheEnd() throws Exception {
        a.clickAt = new double[]{300};
        a.clickOn = true;
        run(new short[3000], 0);
        assertStream(silenceWithClick(12 * Player.BLOCK, 300), written());
    }

    @Test
    public void aClickExactlyAtABlockStartSoundsFromItsFirstSample() throws Exception {
        a.clickAt = new double[]{256};
        a.clickOn = true;
        run(new short[3000], 0);
        assertStream(silenceWithClick(12 * Player.BLOCK, 256), written());
    }

    @Test
    public void aClickAtHalfSpeedIsPlacedInOutputFrames() throws Exception {
        a.clickAt = new double[]{300};
        a.clickOn = true;
        a.speed = 0.5f;
        run(new short[3000], 0);
        short[] w = written();
        // source 300 is reached in the block starting at source 256 (output frame 512): (300 - 256) / 0.5 = 88
        short[] e = silenceWithClick(w.length, 512 + 88);
        assertStream(e, w);
    }

    @Test
    public void twoClicksInTheSameBlockOnlyTheFirstStartsThere() throws Exception {
        a.clickAt = new double[]{10, 20};
        a.clickOn = true;
        run(new short[600], 0);
        assertStream(silenceWithClick(3 * Player.BLOCK, 10), written());
    }

    @Test
    public void clicksAreSilentWhenSwitchedOff() throws Exception {
        a.clickAt = new double[]{300};
        a.clickOn = false;
        run(new short[1000], 0);
        short[] w = written();
        assertTrue(w.length > 0);
        for (short s : w) {
            assertEquals(0, s);
        }
    }

    // --- the track and the end ---------------------------------------------------------------------

    @Test
    public void theTrackIsPlayingWhileWritingAndStoppedAndReleasedAfterwards() throws Exception {
        CapturingAudioTrack.gate = new CountDownLatch(1);
        Player p = new Player(a, new short[1000], Fixtures.SR, 0);
        a.player = p;
        p.start();
        assertTrue(CapturingAudioTrack.FIRST[0].await(20, TimeUnit.SECONDS));
        AudioTrack t = p.track;
        assertEquals(AudioTrack.PLAYSTATE_PLAYING, t.getPlayState());
        assertEquals(AudioTrack.STATE_INITIALIZED, t.getState());
        assertEquals(1, CapturingAudioTrack.LISTENERS.size());
        CapturingAudioTrack.gate.countDown();
        p.join(20000);
        assertFalse(p.isAlive());
        assertEquals(AudioTrack.PLAYSTATE_STOPPED, t.getPlayState());
        assertEquals(AudioTrack.STATE_UNINITIALIZED, t.getState());
    }

    @Test
    public void theEndWaitsForTheBufferedTailAndResetsThePosition() throws Exception {
        a.viewPos = 7;
        long t0 = System.nanoTime();
        run(new short[Player.BLOCK], 0);
        long ms = (System.nanoTime() - t0) / 1_000_000;
        assertTrue("slept " + ms, ms >= 390);
        assertEquals(0, a.viewPos, 0);
    }

    @Test
    public void aStoppedPlayerDoesNotWaitAndDoesNotCountAsReachingTheEnd() throws Exception {
        a.viewPos = 7;
        Player p = new Player(a, new short[100000], Fixtures.SR, 0);
        p.running = false;
        a.player = p;
        long t0 = System.nanoTime();
        p.start();
        p.join(20000);
        long ms = (System.nanoTime() - t0) / 1_000_000;
        assertTrue("took " + ms, ms < 300);
        Fixtures.idle();
        assertEquals(7, a.viewPos, 0);
    }

    @Test
    public void stoppingDuringTheTailWaitIsNotReachingTheEnd() throws Exception {
        a.viewPos = 7;
        Player p = new Player(a, new short[Player.BLOCK], Fixtures.SR, 0);
        a.player = p;
        p.start();
        assertTrue(CapturingAudioTrack.FIRST[0].await(20, TimeUnit.SECONDS));
        Fixtures.pause(80);                 // now in the 400 ms tail wait
        p.running = false;
        p.join(20000);
        Fixtures.idle();
        assertEquals(7, a.viewPos, 0);
    }

    // --- routing -----------------------------------------------------------------------------------

    @Test
    public void theRoutedDeviceIsAskedOnceAndRemembered() throws Exception {
        android.media.AudioDeviceInfo d = CalibrationStoreTest.device(android.media.AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
        CapturingAudioTrack.device = d;
        run(new short[5000], 0);
        assertEquals(1, CapturingAudioTrack.routedCalls);
        assertEquals(CalibrationStore.key(d), a.outputKey);
    }

    @Test
    public void anUnknownRouteIsAskedAgainWithEveryBlock() throws Exception {
        Player p = run(new short[5000], 0);
        assertTrue("asked " + CapturingAudioTrack.routedCalls, CapturingAudioTrack.routedCalls >= p.blocks.size());
        assertEquals(null, a.outputKey);
    }

    @Test
    public void aRoutingChangeIsReportedToTheActivity() throws Exception {
        android.media.AudioDeviceInfo d = CalibrationStoreTest.device(android.media.AudioDeviceInfo.TYPE_WIRED_HEADPHONES);
        Player p = run(new short[300], 0);
        assertEquals(1, CapturingAudioTrack.LISTENERS.size());
        CapturingAudioTrack.device = d;
        CapturingAudioTrack.LISTENERS.get(0).onRoutingChanged(p.track);
        Fixtures.idle();
        assertEquals(CalibrationStore.key(d), a.outputKey);
    }

    // --- speed above 1, interrupts and failures ---------------------------------------------------

    @Test
    public void aClickAtDoubleSpeedIsPlacedInOutputFrames() throws Exception {
        a.clickAt = new double[]{300};
        a.clickOn = true;
        a.speed = 2f;
        run(new short[3000], 0);
        short[] w = written();
        assertStream(silenceWithClick(w.length, 150), w);       // block 0 covers source 0..512: 300 / 2
    }

    Player startShort() throws Exception {
        a.viewPos = 7;
        Player p = new Player(a, new short[Player.BLOCK], Fixtures.SR, 0);
        a.player = p;
        p.start();
        assertTrue(CapturingAudioTrack.FIRST[0].await(20, TimeUnit.SECONDS));
        Fixtures.pause(80);                 // now in the 400 ms tail wait
        return p;
    }

    @Test
    public void anInterruptedTailWaitStillCountsAsReachingTheEnd() throws Exception {
        Player p = startShort();
        p.interrupt();
        p.join(20000);
        assertTrue(p.isInterrupted());      // the caught interrupt is passed on (the flag is set again)
        Fixtures.idle();
        assertEquals(0, a.viewPos, 0);
        assertEquals(null, a.player);
    }

    @Test
    public void anInterruptedTailWaitOfAStoppedPlayerDoesNotCount() throws Exception {
        Player p = startShort();
        p.running = false;
        p.interrupt();
        p.join(20000);
        Fixtures.idle();
        assertEquals(7, a.viewPos, 0);
        assertEquals(null, a.player);
    }

    @Test
    public void aFailingWriteEndsThePlayerWithoutReachingTheEnd() throws Exception {
        CapturingAudioTrack.fail = new IllegalStateException("write");
        a.viewPos = 7;
        run(new short[3000], 0);
        assertEquals(7, a.viewPos, 0);
        assertEquals(null, a.player);
    }

    @Test
    public void anErrorInTheLoopStillReleasesAndReportsTheEnd() throws Exception {
        CapturingAudioTrack.fail = new AssertionError("boom");
        a.viewPos = 7;
        Player p = new Player(a, new short[3000], Fixtures.SR, 0);
        p.setUncaughtExceptionHandler((t, e) -> { });
        a.player = p;
        p.start();
        p.join(20000);
        Fixtures.idle();
        assertEquals(AudioTrack.STATE_UNINITIALIZED, p.track.getState());
        assertEquals(7, a.viewPos, 0);
        assertEquals(null, a.player);
    }

    @Test
    public void aTrackThatCouldNotBeBuiltIsNotReleasedButTheEndIsReported() throws Exception {
        CapturingAudioTrack.noBuffer = true;
        Player p = new Player(a, new short[3000], Fixtures.SR, 0);
        p.setUncaughtExceptionHandler((t, e) -> { });
        a.player = p;
        p.start();
        p.join(20000);
        Fixtures.idle();
        assertEquals(null, p.track);
        assertEquals(null, a.player);
    }
}
