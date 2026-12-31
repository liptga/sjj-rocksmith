package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.fail;

import android.media.MediaFormat;

import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowMediaCodec;
import org.robolectric.shadows.ShadowMediaCodecList;
import org.robolectric.shadows.ShadowMediaExtractor;
import org.robolectric.shadows.util.DataSource;

import java.io.File;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;

/** decode(): MediaExtractor and MediaCodec are Robolectric's shadows; the "codec" hands its input through as PCM. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class DecodeTest {
    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    @Before
    public void setUp() {
        ShadowMediaCodec.addDecoder("test.dec", new ShadowMediaCodec.CodecConfig(1 << 16, 1 << 16,
                (in, out) -> out.put(in)));
    }

    @After
    public void tearDown() {
        ShadowMediaCodec.clearCodecs();
        ShadowMediaExtractor.reset();
        ShadowMediaCodecList.reset();
    }

    static byte[] pcm(int samples) {
        ByteBuffer b = ByteBuffer.allocate(samples * 2).order(ByteOrder.nativeOrder());
        for (int i = 0; i < samples; i++) {
            b.putShort((short) i);
        }
        return b.array();
    }

    /** A file with one registered track (the shadow keys its tracks by the data source of the path). */
    File withTrack(MediaFormat f, byte[]... data) throws Exception {
        File file = tmp.newFile();
        Files.write(file.toPath(), new byte[]{0});
        DataSource ds = DataSource.toDataSource(file.getAbsolutePath());
        ShadowMediaExtractor.addTrack(ds, f, data.length > 0 ? data[0] : new byte[0]);
        return file;
    }

    @Test
    public void monoPcmComesThroughUnchanged() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 44100, 1);
        Mp3Decoder.Decoded d = Mp3Decoder.decode(withTrack(f, pcm(1000)));
        assertEquals(1000, d.pcm.length);
        assertEquals(44100, d.sampleRate);
        assertEquals(0, d.pcm[0]);
        assertEquals(999, d.pcm[999]);
    }

    @Test
    public void stereoIsAveraged() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 48000, 2);
        ByteBuffer b = ByteBuffer.allocate(8 * 4).order(ByteOrder.nativeOrder());
        for (int i = 0; i < 8; i++) {
            b.putShort((short) (i * 100));
            b.putShort((short) (i * 100 + 50));
        }
        Mp3Decoder.Decoded d = Mp3Decoder.decode(withTrack(f, b.array()));
        assertEquals(8, d.pcm.length);
        assertEquals(48000, d.sampleRate);
        assertEquals(25, d.pcm[0]);
        assertEquals(725, d.pcm[7]);
    }

    @Test
    public void theEncoderDelayIsTrimmed() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 44100, 1);
        f.setInteger("encoder-delay", 100);
        Mp3Decoder.Decoded d = Mp3Decoder.decode(withTrack(f, pcm(1000)));
        assertEquals(1000 - 100 - Mp3Decoder.MP3_DECODER_DELAY, d.pcm.length);
        assertEquals(629, d.pcm[0]);
    }

    @Test
    public void aDelayLongerThanTheSignalLeavesNothing() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 44100, 1);
        f.setInteger("encoder-delay", 5000);
        assertEquals(0, Mp3Decoder.decode(withTrack(f, pcm(100))).pcm.length);
    }

    @Test
    public void aLongRecordingGrowsTheBuffer() throws Exception {
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 44100, 1);
        int n = (1 << 22) + 5000;
        Mp3Decoder.Decoded d = Mp3Decoder.decode(withTrack(f, pcm(n)));
        assertEquals(n, d.pcm.length);
    }

    @Test
    public void oneOutputBufferLargerThanTheDoubledBufferStillFits() throws Exception {
        // a single decoded block of more than 2 * 4 Mi samples: the buffer must grow to n + frames, not to 2 * length
        ShadowMediaCodec.addDecoder("test.big", new ShadowMediaCodec.CodecConfig(17 << 20, 17 << 20,
                (in, out) -> out.put(in)));
        MediaFormat f = MediaFormat.createAudioFormat("audio/mpeg", 44100, 1);
        int n = (1 << 23) + 100000;
        Mp3Decoder.Decoded d = Mp3Decoder.decode(withTrack(f, pcm(n)));
        assertEquals(n, d.pcm.length);
        assertEquals((short) (n - 1), d.pcm[n - 1]);
    }

    @Test
    public void nonAudioTracksAreSkippedAndAFileWithoutAudioFails() throws Exception {
        MediaFormat video = new MediaFormat();
        video.setString(MediaFormat.KEY_MIME, "video/avc");
        File f = withTrack(video, pcm(10));
        try {
            Mp3Decoder.decode(f);
            fail();
        } catch (Exception e) {
            assertEquals("no audio track", e.getMessage());
        }
        MediaFormat none = new MediaFormat();
        File g = withTrack(none, pcm(10));
        try {
            Mp3Decoder.decode(g);
            fail();
        } catch (Exception e) {
            assertEquals("no audio track", e.getMessage());
        }
    }

    @Test
    public void theAudioTrackAfterAVideoTrackIsDecoded() throws Exception {
        MediaFormat video = new MediaFormat();
        video.setString(MediaFormat.KEY_MIME, "video/avc");
        File file = withTrack(video, pcm(10));
        ShadowMediaExtractor.addTrack(DataSource.toDataSource(file.getAbsolutePath()),
                MediaFormat.createAudioFormat("audio/mpeg", 22050, 1), pcm(300));
        Mp3Decoder.Decoded d = Mp3Decoder.decode(file);
        assertEquals(300, d.pcm.length);
        assertEquals(22050, d.sampleRate);
    }

    @Test
    public void aMissingFileFails() {
        try {
            Mp3Decoder.decode(new File(tmp.getRoot(), "nothing.mp3"));
            fail();
        } catch (Exception expected) {
            // the extractor cannot open it
        }
    }
}
