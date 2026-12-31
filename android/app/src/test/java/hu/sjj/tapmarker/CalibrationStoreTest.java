package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.content.SharedPreferences;
import android.media.AudioDeviceInfo;

import org.json.JSONObject;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.AudioDeviceInfoBuilder;

/** The output key and the per-output calibration store (the twin of tests/test_outputdev.py). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class CalibrationStoreTest {
    SharedPreferences prefs;

    @Before
    public void setUp() {
        prefs = RuntimeEnvironment.getApplication().getSharedPreferences("t", Context.MODE_PRIVATE);
        prefs.edit().clear().commit();
    }

    /** A device of the given type (the Robolectric builder cannot set a product name). */
    static AudioDeviceInfo device(int type) {
        return AudioDeviceInfoBuilder.newBuilder().setType(type).build();
    }

    @Test
    public void keyFormatting() {
        assertEquals("BUILTIN_SPEAKER: SM-S908B", CalibrationStore.key(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER, "SM-S908B"));
        assertEquals("BLUETOOTH_A2DP: Galaxy Buds2",
                CalibrationStore.key(AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, "  Galaxy\n Buds2 "));
        assertEquals("type 999: unknown", CalibrationStore.key(999, null));
        assertEquals("USB_HEADSET: unknown", CalibrationStore.key(AudioDeviceInfo.TYPE_USB_HEADSET, " "));
        assertEquals("unknown: unknown", CalibrationStore.key(null));
        AudioDeviceInfo d = device(AudioDeviceInfo.TYPE_WIRED_HEADPHONES);
        assertEquals(CalibrationStore.key(d.getType(), d.getProductName()), CalibrationStore.key(d));
        assertTrue(CalibrationStore.key(d).startsWith("WIRED_HEADPHONES: "));
    }

    @Test
    public void typeNames() {
        int[] types = {AudioDeviceInfo.TYPE_BUILTIN_EARPIECE, AudioDeviceInfo.TYPE_BUILTIN_SPEAKER,
                AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
                AudioDeviceInfo.TYPE_LINE_ANALOG, AudioDeviceInfo.TYPE_LINE_DIGITAL,
                AudioDeviceInfo.TYPE_BLUETOOTH_SCO, AudioDeviceInfo.TYPE_BLUETOOTH_A2DP, AudioDeviceInfo.TYPE_HDMI,
                AudioDeviceInfo.TYPE_USB_DEVICE, AudioDeviceInfo.TYPE_USB_ACCESSORY,
                AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_HEARING_AID, 26, 27, 30};
        String[] names = {"BUILTIN_EARPIECE", "BUILTIN_SPEAKER", "WIRED_HEADSET", "WIRED_HEADPHONES", "LINE_ANALOG",
                "LINE_DIGITAL", "BLUETOOTH_SCO", "BLUETOOTH_A2DP", "HDMI", "USB_DEVICE", "USB_ACCESSORY",
                "USB_HEADSET", "HEARING_AID", "BLE_HEADSET", "BLE_SPEAKER", "BLE_BROADCAST"};
        for (int i = 0; i < types.length; i++) {
            assertEquals(names[i], CalibrationStore.typeName(types[i]));
        }
        assertEquals("type 0", CalibrationStore.typeName(0));
    }

    @Test
    public void storeRoundTrip() throws Exception {
        assertEquals(0, CalibrationStore.load(prefs).length());
        assertNull(CalibrationStore.get(prefs, "k"));
        JSONObject e1 = new JSONObject().put("offset_ms", 60.5).put("se_ms", 2.0).put("device", "samsung SM-S908B");
        CalibrationStore.put(prefs, "BUILTIN_SPEAKER: SM-S908B", e1);
        JSONObject store = CalibrationStore.put(prefs, "BLUETOOTH_A2DP: Buds",
                new JSONObject().put("offset_ms", 230.0));
        assertEquals(2, store.length());
        assertEquals(60.5, CalibrationStore.get(prefs, "BUILTIN_SPEAKER: SM-S908B").getDouble("offset_ms"), 0);
        CalibrationStore.put(prefs, "BUILTIN_SPEAKER: SM-S908B", new JSONObject().put("offset_ms", 58.0));
        assertEquals(58.0, CalibrationStore.get(prefs, "BUILTIN_SPEAKER: SM-S908B").getDouble("offset_ms"), 0);
        assertEquals(230.0, CalibrationStore.get(prefs, "BLUETOOTH_A2DP: Buds").getDouble("offset_ms"), 0);
    }

    @Test
    public void corruptValueIsAnEmptyStore() throws Exception {
        prefs.edit().putString(CalibrationStore.PREF, "{not json").commit();
        assertEquals(0, CalibrationStore.load(prefs).length());
        prefs.edit().putString(CalibrationStore.PREF, "{\"bad\": 3}").commit();
        assertNull(CalibrationStore.get(prefs, "bad"));
    }

    @Test
    public void activityRemembersTheRoutedOutput() {
        MainActivity a = Fixtures.activity();
        assertNull(a.outputKey);
        Player p = new Player(a, new short[10], Fixtures.SR, 0);
        a.routedTo(p, null);
        assertNull(a.outputKey);
        AudioDeviceInfo d = device(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER);
        a.routedTo(p, d);
        assertEquals(CalibrationStore.key(d), a.outputKey);
        assertEquals(a.outputKey, p.key);
        assertTrue(a.outputKey.startsWith("BUILTIN_SPEAKER: "));
    }
}
