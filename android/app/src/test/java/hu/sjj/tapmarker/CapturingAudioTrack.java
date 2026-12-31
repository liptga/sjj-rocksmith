package hu.sjj.tapmarker;

import android.media.AudioDeviceInfo;
import android.media.AudioRouting;
import android.media.AudioTrack;
import android.os.Handler;

import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;
import org.robolectric.shadows.ShadowAudioTrack;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Robolectric shadow that records the 16-bit blocks written to an AudioTrack and answers getRoutedDevice(). */
@Implements(AudioTrack.class)
public class CapturingAudioTrack extends ShadowAudioTrack {
    static final List<Short> OUT = new ArrayList<>();
    static final CountDownLatch[] FIRST = {new CountDownLatch(1)};
    static volatile CountDownLatch gate;           // when set, a write waits for it
    static volatile AudioDeviceInfo device;
    static volatile int routedCalls;
    static volatile boolean noBuffer;              // getMinBufferSize fails (the player has no track yet)
    static volatile Throwable fail;                // RuntimeException or Error thrown by the next writes
    static final List<AudioRouting.OnRoutingChangedListener> LISTENERS = new ArrayList<>();

    static void reset() {
        synchronized (OUT) {
            OUT.clear();
        }
        FIRST[0] = new CountDownLatch(1);
        gate = null;
        device = null;
        routedCalls = 0;
        fail = null;
        noBuffer = false;
        LISTENERS.clear();
    }

    @Implementation
    protected int native_write_short(short[] data, int offset, int size, int format, boolean blocking) {
        Throwable f = fail;
        if (f instanceof Error) {
            throw (Error) f;
        }
        if (f != null) {
            throw (RuntimeException) f;
        }
        synchronized (OUT) {
            for (int i = 0; i < size; i++) {
                OUT.add(data[offset + i]);
            }
        }
        FIRST[0].countDown();
        CountDownLatch g = gate;
        if (g != null) {
            try {
                g.await(20, TimeUnit.SECONDS);
            } catch (InterruptedException e) {
                throw new AssertionError(e);
            }
        }
        return size;
    }

    @Implementation
    public AudioDeviceInfo getRoutedDevice() {
        routedCalls++;
        return device;
    }

    @Implementation
    public void addOnRoutingChangedListener(AudioRouting.OnRoutingChangedListener listener, Handler handler) {
        LISTENERS.add(listener);
    }

    @Implementation
    public static int getMinBufferSize(int sampleRate, int channelConfig, int audioFormat) {
        if (noBuffer) {
            throw new IllegalArgumentException("no buffer");
        }
        return 4096;
    }
}
