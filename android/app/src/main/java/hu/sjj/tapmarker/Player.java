package hu.sjj.tapmarker;

import android.media.AudioAttributes;
import android.media.AudioDeviceInfo;
import android.media.AudioFormat;
import android.media.AudioRouting;
import android.media.AudioTimestamp;
import android.media.AudioTrack;
import android.os.Handler;

import java.util.ArrayList;
import java.util.List;

/**
 * Streams the song through an AudioTrack with linear-resampling speed and knows what is audible when. What it
 * needs from the activity (speed, click state, the UI handler, the two callbacks) comes through {@link Host}; the
 * values are read at the same points as when it was an inner class of MainActivity (the host's fields are volatile).
 */
public class Player extends Thread {
    /** What the player reads from and reports to the activity. */
    interface Host {
        Handler handler();                  // the UI thread's handler

        boolean calibrating();              // a calibration is running (plays at speed 1.00)

        float playSpeed();

        double[] clickTimes();              // earlier taps in samples (sorted)

        boolean clickEnabled();

        void onPlayerEnded(Player p, boolean reachedEnd);

        void routedTo(Player p, AudioDeviceInfo d);
    }

    static final int BLOCK = 256;           // frames per write, ~6 ms

    static final short[] CLICK = new short[1100];     // 25 ms of a decaying 1.8 kHz tone, played at every earlier tap

    static {
        for (int i = 0; i < CLICK.length; i++) {
            CLICK[i] = (short) (16000 * Math.sin(2 * Math.PI * 1800 * i / 44100.0) * Math.exp(-i / 180.0));
        }
    }

    final Host host;
    final short[] data;
    final int sr;
    volatile boolean running = true;
    AudioTrack track;
    final List<double[]> blocks = new ArrayList<>();   // per block: output frame of its start, source position, speed

    final double startPos;
    String key;                                         // the output it plays on (UI thread; null: not known)

    Player(Host host, short[] data, int sr, double startPos) {
        this.host = host;
        this.data = data;
        this.sr = sr;
        this.startPos = startPos;
    }

    @Override
    public void run() {
        boolean reachedEnd = false;
        try {
            track = buildTrack();
            short[] buf = new short[BLOCK];
            double pos = startPos;
            long outFrames = 0;
            int n = data.length;
            boolean routed = false;
            AudioTrack tr = track;
            track.addOnRoutingChangedListener((AudioRouting r) -> host.routedTo(this, tr.getRoutedDevice()), host.handler());
            track.play();
            while (running) {
                float spd = host.calibrating() ? 1f : host.playSpeed();          // a calibration always plays at 1.00
                int trig = clickTrigger(pos, spd);
                fillBlock(buf, pos, spd, trig);
                synchronized (blocks) {
                    blocks.add(new double[]{outFrames, pos, spd});
                    if (blocks.size() > 1024) {
                        blocks.remove(0);
                    }
                }
                track.write(buf, 0, BLOCK);
                if (!routed) {
                    AudioDeviceInfo d = track.getRoutedDevice();     // known once the track is playing
                    if (d != null) {
                        host.handler().post(() -> host.routedTo(this, d));
                        routed = true;
                    }
                }
                outFrames += BLOCK;
                pos += BLOCK * spd;
                if (pos >= n - 1) {
                    reachedEnd = true;
                    break;
                }
            }
            if (reachedEnd) {
                Thread.sleep(400);   // let the buffered tail be heard
            }
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
        } catch (Exception ignored) {
            // playback errors just end the playback; finish() below reports it
        } finally {
            finish(reachedEnd);
        }
    }

    private AudioTrack buildTrack() {
        int min = AudioTrack.getMinBufferSize(sr, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT);
        return new AudioTrack.Builder()
                .setAudioAttributes(new AudioAttributes.Builder()
                        .setUsage(AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_MUSIC).build())
                .setAudioFormat(new AudioFormat.Builder().setSampleRate(sr)
                        .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                .setBufferSizeInBytes(Math.max(min, BLOCK * 2 * 4))
                .setTransferMode(AudioTrack.MODE_STREAM)
                .setPerformanceMode(AudioTrack.PERFORMANCE_MODE_LOW_LATENCY)
                .build();
    }

    /** Output frame of the block at pos at which an earlier tap's click starts, or -1. */
    private int clickTrigger(double pos, float spd) {
        double[] cl = host.clickTimes();
        if (!host.clickEnabled() || cl.length == 0) {
            return -1;
        }
        int k = java.util.Arrays.binarySearch(cl, pos);
        k = k < 0 ? -k - 1 : k;
        if (k < cl.length && cl[k] < pos + BLOCK * spd) {
            return (int) ((cl[k] - pos) / spd);
        }
        return -1;
    }

    private int clickPos = -1;           // index into CLICK while a click sounds (player thread only)

    /** Resamples one block of the source at pos into buf and mixes the tap click in. */
    private void fillBlock(short[] buf, double pos, float spd, int trig) {
        int n = data.length;
        for (int i = 0; i < BLOCK; i++) {
            double p = pos + i * spd;
            int i0 = (int) p;
            if (i0 >= n - 1) {
                buf[i] = 0;
            } else {
                double fr = p - i0;
                buf[i] = (short) (data[i0] * (1 - fr) + data[i0 + 1] * fr);
            }
            if (i == trig) {
                clickPos = 0;
            }
            if (clickPos >= 0) {
                buf[i] = (short) Math.max(-32768, Math.min(32767, buf[i] + CLICK[clickPos]));
                clickPos++;
                if (clickPos >= CLICK.length) {
                    clickPos = -1;
                }
            }
        }
    }

    private void finish(boolean reachedEnd) {
        if (track != null) {
            try {
                track.stop();
            } catch (Exception ignored) {
                // stop() may throw if the track is not playing; release() follows anyway
            }
            track.release();
        }
        final boolean end = reachedEnd && running;
        running = false;
        host.handler().post(() -> host.onPlayerEnded(this, end));
    }

    /** Source position (samples) that is audible at the System.nanoTime() value `nano`. */
    double heard(long nano) {
        AudioTrack t = track;
        if (t == null) {
            return 0;
        }
        long out;
        AudioTimestamp ts = new AudioTimestamp();
        try {
            if (t.getTimestamp(ts)) {
                out = ts.framePosition + (long) ((nano - ts.nanoTime) * 1e-9 * sr);
            } else {
                out = t.getPlaybackHeadPosition();
            }
        } catch (Exception e) {
            return 0;
        }
        synchronized (blocks) {
            if (blocks.isEmpty()) {
                return 0;
            }
            double[] pick = blocks.get(0);
            for (double[] b : blocks) {
                if (b[0] <= out) {
                    pick = b;
                } else {
                    break;
                }
            }
            return Math.max(0, pick[1] + (out - pick[0]) * pick[2]);
        }
    }
}
