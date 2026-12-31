package hu.sjj.tapmarker;

import android.media.MediaCodec;
import android.media.MediaExtractor;
import android.media.MediaFormat;

import java.io.File;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;

/** Decodes an audio file to mono 16-bit PCM in memory (MediaExtractor + MediaCodec). */
final class Mp3Decoder {
    static final int MP3_DECODER_DELAY = 529;

    private Mp3Decoder() {
    }

    static class Decoded {
        short[] pcm;
        int sampleRate;
    }

    /** Index of the first audio track of the extractor, or -1. */
    private static int findAudioTrack(MediaExtractor ex) {
        for (int i = 0; i < ex.getTrackCount(); i++) {
            String mime = ex.getTrackFormat(i).getString(MediaFormat.KEY_MIME);
            if (mime != null && mime.startsWith("audio/")) {
                return i;
            }
        }
        return -1;
    }

    /** Queues the next input sample; returns true once the end-of-stream marker has been queued. */
    private static boolean feedInput(MediaCodec codec, MediaExtractor ex) {
        int ib = codec.dequeueInputBuffer(10000);
        if (ib < 0) {
            return false;
        }
        int size = ex.readSampleData(codec.getInputBuffer(ib), 0);
        if (size < 0) {
            codec.queueInputBuffer(ib, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM);
            return true;
        }
        codec.queueInputBuffer(ib, 0, size, ex.getSampleTime(), 0);
        ex.advance();
        return false;
    }

    /** Growing mono 16-bit PCM buffer that the decoder output is mixed down into. */
    private static class PcmSink {
        short[] out = new short[(int) Math.min(Integer.MAX_VALUE / 2, 1L << 22)];
        int n = 0;

        void append(ByteBuffer buf, MediaCodec.BufferInfo info, int ch) {
            buf.order(ByteOrder.nativeOrder());
            buf.position(info.offset);
            buf.limit(info.offset + info.size);
            java.nio.ShortBuffer sb = buf.asShortBuffer();
            int frames = sb.remaining() / ch;
            if (n + frames > out.length) {
                out = java.util.Arrays.copyOf(out, Math.max(out.length * 2, n + frames));
            }
            for (int i = 0; i < frames; i++) {
                int sum = 0;
                for (int c = 0; c < ch; c++) {
                    sum += sb.get();
                }
                out[n++] = (short) (sum / ch);
            }
        }
    }

    /** Decodes the whole file to mono 16-bit PCM in memory; trims the encoder delay like libsndfile does. */
    static Decoded decode(File f) throws Exception {
        MediaExtractor ex = new MediaExtractor();
        ex.setDataSource(f.getAbsolutePath());
        int track = findAudioTrack(ex);
        if (track < 0) {
            throw new IOException("no audio track");
        }
        MediaFormat fmt = ex.getTrackFormat(track);
        ex.selectTrack(track);
        int skip = fmt.containsKey("encoder-delay") ? fmt.getInteger("encoder-delay") + MP3_DECODER_DELAY : 0;
        MediaCodec codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME));
        codec.configure(fmt, null, null, 0);
        codec.start();
        int sr = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE);
        int ch = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
        PcmSink sink = new PcmSink();
        MediaCodec.BufferInfo info = new MediaCodec.BufferInfo();
        boolean inDone = false;
        boolean outDone = false;
        while (!outDone) {
            if (!inDone) {
                inDone = feedInput(codec, ex);
            }
            int ob = codec.dequeueOutputBuffer(info, 10000);
            if (ob == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                MediaFormat of = codec.getOutputFormat();
                sr = of.getInteger(MediaFormat.KEY_SAMPLE_RATE);
                ch = of.getInteger(MediaFormat.KEY_CHANNEL_COUNT);
            } else if (ob >= 0) {
                sink.append(codec.getOutputBuffer(ob), info, ch);
                codec.releaseOutputBuffer(ob, false);
                if ((info.flags & MediaCodec.BUFFER_FLAG_END_OF_STREAM) != 0) {
                    outDone = true;
                }
            }
        }
        codec.stop();
        codec.release();
        ex.release();
        Decoded d = new Decoded();
        skip = Math.min(skip, sink.n);
        d.pcm = java.util.Arrays.copyOfRange(sink.out, skip, sink.n);
        d.sampleRate = sr;
        return d;
    }
}
