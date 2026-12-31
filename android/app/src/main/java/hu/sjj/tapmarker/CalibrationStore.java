package hu.sjj.tapmarker;

import android.content.SharedPreferences;
import android.media.AudioDeviceInfo;

import org.json.JSONException;
import org.json.JSONObject;

/**
 * The audio output key of the app and the calibration store kept per key (the Android side of
 * tools/sjjrs/outputdev.py).
 *
 * <p>Key: {@code "<AudioDeviceInfo type name>: <productName>"} of the device the player's AudioTrack is routed to
 * (known once it plays; Player follows route changes with an OnRoutingChangedListener), e.g.
 * {@code "BUILTIN_SPEAKER: SM-S908B"} or {@code "BLUETOOTH_A2DP: Galaxy Buds2"}.
 *
 * <p>Store: the SharedPreferences entry {@code calibration}, holding the JSON of the store shared with the PC tap
 * window ({@code {"<output key>": Calibration.entry(...), ...}}). A missing or corrupt value reads as an empty store.
 */
final class CalibrationStore {
    static final String PREF = "calibration";

    private CalibrationStore() {
    }

    /** The name of an AudioDeviceInfo type constant without the TYPE_ prefix ("type N" for unknown ones). */
    static String typeName(int type) {
        switch (type) {
            case AudioDeviceInfo.TYPE_BUILTIN_EARPIECE: return "BUILTIN_EARPIECE";
            case AudioDeviceInfo.TYPE_BUILTIN_SPEAKER: return "BUILTIN_SPEAKER";
            case AudioDeviceInfo.TYPE_WIRED_HEADSET: return "WIRED_HEADSET";
            case AudioDeviceInfo.TYPE_WIRED_HEADPHONES: return "WIRED_HEADPHONES";
            case AudioDeviceInfo.TYPE_LINE_ANALOG: return "LINE_ANALOG";
            case AudioDeviceInfo.TYPE_LINE_DIGITAL: return "LINE_DIGITAL";
            case AudioDeviceInfo.TYPE_BLUETOOTH_SCO: return "BLUETOOTH_SCO";
            case AudioDeviceInfo.TYPE_BLUETOOTH_A2DP: return "BLUETOOTH_A2DP";
            case AudioDeviceInfo.TYPE_HDMI: return "HDMI";
            case AudioDeviceInfo.TYPE_USB_DEVICE: return "USB_DEVICE";
            case AudioDeviceInfo.TYPE_USB_ACCESSORY: return "USB_ACCESSORY";
            case AudioDeviceInfo.TYPE_USB_HEADSET: return "USB_HEADSET";
            case AudioDeviceInfo.TYPE_HEARING_AID: return "HEARING_AID";
            case 26: return "BLE_HEADSET";          // API 31
            case 27: return "BLE_SPEAKER";          // API 31
            case 30: return "BLE_BROADCAST";        // API 33
            default: return "type " + type;
        }
    }

    /** Blanks squeezed, "unknown" for an empty text (like outputdev.key's tidy). */
    static String tidy(CharSequence s) {
        String t = s == null ? "" : s.toString().trim().replaceAll("\\s+", " ");
        return t.isEmpty() ? "unknown" : t;
    }

    /** The key of an output device: "<type name>: <product name>". */
    static String key(int type, CharSequence product) {
        return typeName(type) + ": " + tidy(product);
    }

    /** The key of a routed device ("unknown: unknown" for null). */
    static String key(AudioDeviceInfo d) {
        return d == null ? "unknown: unknown" : key(d.getType(), d.getProductName());
    }

    /** The calibration store {key: entry}; empty when the preference is missing or not a JSON object. */
    static JSONObject load(SharedPreferences prefs) {
        String s = prefs.getString(PREF, null);
        if (s != null) {
            try {
                return new JSONObject(s);
            } catch (JSONException ignored) {
                // a corrupt value only means "calibrate again"
            }
        }
        return new JSONObject();
    }

    static void save(SharedPreferences prefs, JSONObject store) {
        prefs.edit().putString(PREF, store.toString()).apply();
    }

    /** Store (or replace) the calibration of one output device and return the whole store. */
    static JSONObject put(SharedPreferences prefs, String outputKey, JSONObject entry) throws JSONException {
        JSONObject store = load(prefs);
        store.put(outputKey, entry);
        save(prefs, store);
        return store;
    }

    /** The stored calibration of an output device (null when it has none or the value is not an object). */
    static JSONObject get(SharedPreferences prefs, String outputKey) {
        return load(prefs).optJSONObject(outputKey);
    }
}
