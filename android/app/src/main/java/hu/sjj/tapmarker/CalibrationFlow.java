package hu.sjj.tapmarker;

import android.app.AlertDialog;
import android.content.Context;
import android.content.res.AssetManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.view.Gravity;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.SeekBar;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;

/**
 * The tap calibration of the app: how late the user taps on the current audio output (the twin of tools/tap_calibration.py).
 *
 * <p>The pieces of {@code calibration/} (packaged as the assets {@code calibration/...} by app/build.gradle: the
 * MP3s, their reference tap files and calibration.json) are decoded through the same {@code Mp3Decoder.decode} path
 * as the songs and played on the same full-screen tap surface ({@code TapView}). There is no listening run: the
 * picture of the piece is on the screen, Play (or a touch / volume key while stopped) starts it from the beginning and
 * every tap counts at once; speed is 1.00 and the click at taps is off. Every piece can be started over as often as
 * wished (the piece buttons, Again, Stop); a piece that reaches its end keeps its taps as its result and the next
 * piece without a result comes up. The taps are recorded raw (the calibration is not applied). When every piece has a
 * result {@code Calibration.overall} gives the offset and the result dialog shows it with the per-piece numbers;
 * "Repeat failing pieces" (or "Repeat all pieces" when none failed but the SE is too large) drops those results,
 * "Back to the pieces" keeps all of them, and "Save" (offered only when the result is {@code ok}) stores it under the
 * output key ({@code CalibrationStore}).
 *
 * <p>The output key is known only once an AudioTrack plays: the first piece's playback gives it, and a different
 * output reported during the calibration starts it again for the new output. While the calibration runs, the open
 * song (samples, spectrogram, taps, position) is put aside and restored afterwards; nothing is written to tap files.
 *
 * <p>{@link #songScores} reads the beat tightness score of every song ({@code calibration/song_beat_scores.json},
 * written by tools/beat_tightness.py --song-scores): the taps of a song are corrected with its own offset
 * ({@code Calibration.tapOffsetMs}).
 */
final class CalibrationFlow {
    static final String ASSETS = "calibration";
    private static final String K_SCORE = "score";

    /** Decodes one MP3 (replaced by the tests: Robolectric has no MP3 decoder). */
    interface Decoder {
        Mp3Decoder.Decoded decode(File f) throws Exception;
    }

    static Decoder decoder = Mp3Decoder::decode;
    static List<Piece> cached;          // the decoded material, once per process
    static Map<Integer, Double> scores; // the songs' beat tightness scores, once per process

    /** One calibration piece: what calibration.json says about it, its reference onsets and its decoded audio. */
    static final class Piece {
        String stem;
        String title;
        String tap;
        Double beat;
        double[] ref;
        short[] pcm;
        int sampleRate;
        Spectrogram.Spec spec;
    }

    static String readText(AssetManager am, String path) throws Exception {
        try (InputStream in = am.open(path)) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            MainActivity.copy(in, bo);
            return new String(bo.toByteArray(), StandardCharsets.UTF_8);
        }
    }

    /** The "(x s)" times of a tap file text, ascending. */
    static double[] parseMarks(String text) {
        List<Double> l = new ArrayList<>();
        for (String line : text.split("\n")) {
            Matcher m = Marks.MARK_RE.matcher(line);
            if (m.find()) {
                l.add(Double.parseDouble(m.group(1)));
            }
        }
        double[] out = new double[l.size()];
        for (int i = 0; i < out.length; i++) {
            out[i] = l.get(i);
        }
        Arrays.sort(out);
        return out;
    }

    /** {song number: beat tightness score} of a song_beat_scores.json text; empty when it cannot be read. */
    static Map<Integer, Double> parseSongScores(String json) {
        Map<Integer, Double> out = new LinkedHashMap<>();
        try {
            JSONObject o = new JSONObject(json).getJSONObject("scores");
            JSONArray names = o.names();
            for (int i = 0; names != null && i < names.length(); i++) {
                String n = names.getString(i);
                out.put(Integer.parseInt(n), o.getDouble(n));
            }
        } catch (Exception e) {
            out.clear();
        }
        return out;
    }

    /** The songs' beat tightness scores of the assets (cached; empty when the asset is missing). */
    static synchronized Map<Integer, Double> songScores(Context c) {
        if (scores == null) {
            String text;
            try {
                text = readText(c.getAssets(), ASSETS + "/song_beat_scores.json");
            } catch (Exception e) {
                text = "";
            }
            scores = parseSongScores(text);
        }
        return scores;
    }

    /** The calibration pieces in play order (slow: decodes all of them; meant for a worker thread; cached). */
    static synchronized List<Piece> material(Context c) throws Exception {
        if (cached != null) {
            return cached;
        }
        AssetManager am = c.getAssets();
        JSONArray arr = new JSONObject(readText(am, ASSETS + "/calibration.json")).getJSONArray("pieces");
        File dir = new File(c.getCacheDir(), ASSETS);
        dir.mkdirs();
        List<Piece> out = loadPieces(am, dir, arr);
        cached = out;
        return out;
    }

    /** The beat tightness score of a piece's "beat" object; null when it has none. */
    static Double beatScore(JSONObject beat) throws Exception {
        return beat != null && !beat.isNull(K_SCORE) ? beat.getDouble(K_SCORE) : null;   // isNull: missing or null
    }

    /** The pieces of the "pieces" array of calibration.json, decoded (the mp3s are copied into `dir` first). */
    static List<Piece> loadPieces(AssetManager am, File dir, JSONArray arr) throws Exception {
        List<Piece> out = new ArrayList<>();
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.getJSONObject(i);
            Piece p = new Piece();
            p.stem = o.getString("stem");
            p.title = o.getString("title");
            p.tap = o.optString("tap", "Tap every note");
            JSONObject beat = o.optJSONObject("beat");
            p.beat = beatScore(beat);
            p.ref = parseMarks(readText(am, ASSETS + "/" + p.stem + "_marks.txt"));
            File f = new File(dir, p.stem + ".mp3");         // MediaExtractor needs a file
            try (InputStream in = am.open(ASSETS + "/" + p.stem + ".mp3"); OutputStream os = new FileOutputStream(f)) {
                MainActivity.copy(in, os);
            }
            Mp3Decoder.Decoded d = decoder.decode(f);
            p.pcm = d.pcm;
            p.sampleRate = d.sampleRate;
            p.spec = Spectrogram.spectrogram(d.pcm, d.sampleRate);
            out.add(p);
        }
        if (out.isEmpty()) {
            throw new IOException("calibration.json lists no piece");
        }
        return out;
    }

    static String ms(Double v) {
        return v == null ? "-" : String.format(Locale.US, "%.1f", v);
    }

    static String offset(Double v) {
        return v == null ? "-" : String.format(Locale.US, "%+.1f ms", v);
    }

    /** The phone model, e.g. "samsung SM-S908B". */
    static String device() {
        return CalibrationStore.tidy(Build.MANUFACTURER + " " + Build.MODEL);
    }

    // --- the flow ------------------------------------------------------------------------------------

    final MainActivity a;
    final List<Piece> pieces;
    final Runnable then;                // after a saved calibration; null: back to the screen it was started from
    final boolean fromTapScreen;
    String key;                         // the output being calibrated (null until the first piece plays)
    int index;                          // the piece on the screen
    final Map<String, Calibration.Piece> results = new LinkedHashMap<>();  // stem -> its latest complete run
    Calibration.Result result;
    AlertDialog dialog;                 // the result dialog or a question, while shown

    // the song put aside
    final short[] songPcm;
    final int songRate;
    final Spectrogram.Spec songSpec;
    final List<Double> songTaps;
    final double songPos;
    final boolean songDirty;

    // the screen
    FrameLayout screen;
    LinearLayout bottom;
    Button playBtn;
    final List<Button> pieceBtns = new ArrayList<>();
    TextView infoTv;
    TextView titleTv;
    TextView tapTv;
    SeekBar progress;

    CalibrationFlow(MainActivity a, List<Piece> pieces, Runnable then, boolean fromTapScreen) {
        this.a = a;
        this.pieces = pieces;
        this.then = then;
        this.fromTapScreen = fromTapScreen;
        songPcm = a.pcm;
        songRate = a.sampleRate;
        songSpec = a.spec;
        songTaps = new ArrayList<>(a.markTimes);
        songPos = a.viewPos;
        songDirty = a.dirty;
        build();
    }

    void build() {
        screen = new FrameLayout(a);
        screen.addView(new TapView(a, a), new FrameLayout.LayoutParams(-1, -1));
        LinearLayout bar = new LinearLayout(a);
        bar.setOrientation(LinearLayout.VERTICAL);
        bar.setPadding(a.dp(6), a.dp(14), a.dp(6), a.dp(4));
        bar.setBackgroundColor(Color.argb(110, 0, 0, 0));
        LinearLayout r1 = a.row();
        r1.addView(a.small("◀ Cancel", v -> back()));
        playBtn = a.small("▶ Tap", v -> toggle());
        r1.addView(playBtn);
        r1.addView(a.small("Again", v -> again()));
        LinearLayout r2 = a.row();
        TextView pl = a.text("Piece ", 14);
        pl.setTextColor(Color.WHITE);
        r2.addView(pl);
        for (int i = 0; i < pieces.size(); i++) {
            final int k = i;
            Button b = a.small(String.valueOf(i + 1), v -> select(k));
            pieceBtns.add(b);
            r2.addView(b);
        }
        bar.addView(r1);
        bar.addView(r2);
        screen.addView(bar, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START));
        bottom = new LinearLayout(a);
        bottom.setOrientation(LinearLayout.VERTICAL);
        bottom.setBackgroundColor(Color.argb(140, 0, 0, 0));
        infoTv = a.lyricLine(14, Color.rgb(170, 170, 170), false);
        titleTv = a.lyricLine(17, Color.WHITE, true);
        tapTv = a.lyricLine(14, Color.rgb(255, 230, 120), false);
        progress = new SeekBar(a);
        progress.setMax(MainActivity.PROGRESS_MAX);
        progress.setEnabled(false);             // only a progress bar: a piece is always tapped from its start
        progress.setPadding(a.dp(16), a.dp(8), a.dp(16), a.dp(14));
        bottom.addView(infoTv);
        bottom.addView(titleTv);
        bottom.addView(tapTv);
        bottom.addView(progress, new LinearLayout.LayoutParams(-1, a.dp(MainActivity.PROGRESS_H_DP)));
        screen.addView(bottom, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
    }

    /** Puts the screen up at piece 1. */
    void open() {
        setPiece(0);
        a.immersive(screen);
    }

    boolean playing() {
        return a.player != null;
    }

    Piece current() {
        return pieces.get(index);
    }

    /** Prepares piece `i` (stopped, at its start, without taps). */
    void setPiece(int i) {
        index = i;
        Piece p = current();
        a.pcm = p.pcm;
        a.sampleRate = p.sampleRate;
        a.spec = p.spec;
        reset();
    }

    /** Back to the start of the current run (its taps are dropped). */
    void reset() {
        a.viewPos = 0;
        a.markTimes.clear();
        a.marksChanged();
        show();
    }

    /** Plays the piece on the screen from its start; the taps count at once. */
    void start() {
        if (playing() || dialog != null) {
            return;
        }
        reset();
        a.startPlay(); // its setPlayLabel() refreshes this screen through cal.show()
    }

    void toggle() {
        if (playing()) {
            a.stopPlayer();
            reset();
        } else {
            start();
        }
    }

    /** Restarts the current run from the start. */
    void again() {
        a.stopPlayer();
        start();
    }

    /** Goes to piece `i`, at its start; a running run is dropped, the results of the pieces are kept. */
    void select(int i) {
        a.stopPlayer();
        setPiece(i);
    }

    /** A run ended: at the end of the piece its taps are the piece's result, else (stream lost) it starts over. */
    void ended(boolean reachedEnd) {
        if (!reachedEnd) {
            reset();
            return;
        }
        Piece p = current();
        double[] taps = new double[a.markTimes.size()];
        for (int i = 0; i < taps.length; i++) {
            taps[i] = a.markTimes.get(i);
        }
        results.put(p.stem, Calibration.piece(taps, p.ref, p.beat));
        int next = -1;
        for (int i = 0; i < pieces.size(); i++) {        // the next piece without a result (after this one first)
            if (!results.containsKey(pieces.get(i).stem) && (next < 0 || (next < index && i > index))) {
                next = i;
            }
        }
        if (next >= 0) {
            setPiece(next);
        } else {
            reset();
            showResult();
        }
    }

    void show() {
        if (playBtn == null) {
            return;
        }
        playBtn.setText(playing() ? "Stop" : "▶ Tap");
        for (int i = 0; i < pieceBtns.size(); i++) {
            String mark = results.containsKey(pieces.get(i).stem) ? " ✓" : "";
            pieceBtns.get(i).setText(i == index ? "[" + (i + 1) + "]" + mark : (i + 1) + mark);
        }
        Piece p = current();
        infoTv.setText("Piece " + (index + 1) + " of " + pieces.size()
                + (p.beat != null ? String.format(Locale.US, "   (beat tightness %.0f)", p.beat) : "")
                + (results.containsKey(p.stem) ? "   (done - tap it again to replace it)" : "")
                + "\nOutput: " + (key != null ? key : "known once the piece plays"));
        titleTv.setText(p.title);
        tapTv.setText(p.tap + " - from the start to the end. Touch the screen or a volume key; while stopped it "
                + "starts the piece.");
    }

    void tick() {
        double d = a.duration();
        progress.setProgress(d > 0 ? (int) Math.round(Math.min(1, a.viewPos / d) * MainActivity.PROGRESS_MAX) : 0);
    }

    /** The player reported its output: the first one is the calibrated output, another one starts it again. */
    void routed(String k) {
        if (key == null) {
            key = k;
            show();
            return;
        }
        if (k.equals(key)) {
            return;
        }
        a.stopPlayer();
        key = k;
        results.clear();
        setPiece(0);
        dialog = new AlertDialog.Builder(a).setTitle("Audio output changed")
                .setMessage("The audio output is now\n" + k + "\nThe calibration starts again for this output.")
                .setPositiveButton("OK", null)
                .setOnDismissListener(d -> dialog = null)
                .show();
    }

    // --- the result ----------------------------------------------------------------------------------

    String resultText(Calibration.Result r) {
        StringBuilder sb = new StringBuilder();
        sb.append("Output: ").append(key != null ? key : CalibrationStore.key(null)).append("\n");
        if (r.offset != null) {
            sb.append(String.format(Locale.US, "Standard error %.1f ms, %d taps matched\n", r.se, r.nMatched))
                    .append("(positive: you tap after the note, negative: before it)\n");
        }
        sb.append('\n');
        appendPieceLines(sb, r);
        sb.append('\n');
        if (r.ok) {
            sb.append("The calibration is good. Save stores it for this output.");
        } else {
            sb.append("Not good enough yet - ").append(String.join("; ", failureReasons(r))).append('.');
        }
        if (r.fit != null) {
            sb.append(String.format(Locale.US, "\n\nThe delay depends on the beat tightness: %+.0f ms %+.0f ms per "
                    + "100 points.", r.fit[0], r.fit[1] * 100));
        }
        return sb.toString();
    }

    private void appendPieceLines(StringBuilder sb, Calibration.Result r) {
        for (int i = 0; i < pieces.size(); i++) {
            Piece p = pieces.get(i);
            Calibration.Piece q = r.pieces.get(p.stem);
            if (q == null) {
                continue;
            }
            sb.append(i + 1).append(". ").append(p.title)
                    .append(q.beat != null ? String.format(Locale.US, " (beat %.0f)", q.beat) : "").append('\n')
                    .append(String.format(Locale.US, "   %d taps, %d / %d matched (%.0f %%)\n", q.nTaps, q.nMatched,
                            q.nRef, q.coverage * 100))
                    .append("   median ").append(offset(q.median)).append(", MAD ").append(ms(q.mad))
                    .append(", SE ").append(ms(q.se)).append(q.valid ? " - valid" : " - NOT VALID").append('\n');
        }
    }

    private List<String> failureReasons(Calibration.Result r) {
        List<String> why = new ArrayList<>();
        if (!r.failing.isEmpty()) {
            List<String> names = new ArrayList<>();
            for (Piece p : pieces) {
                if (r.failing.contains(p.stem)) {
                    names.add(p.title);
                }
            }
            why.add(String.format(Locale.US, "not tapped steadily or completely enough: %s (a piece needs "
                    + "%.0f %% of its notes and at most %.0f ms MAD)", String.join(", ", names),
                    Calibration.MIN_COVERAGE * 100, Calibration.MAX_MAD_MS));
        }
        if (r.se != null && r.se > Calibration.MAX_SE_MS) {
            why.add(String.format(Locale.US, "the standard error is above %.0f ms", Calibration.MAX_SE_MS));
        }
        if (why.isEmpty()) {
            why.add("no piece could be used");
        }
        return why;
    }

    void showResult() {
        Map<String, Calibration.Piece> ordered = new LinkedHashMap<>();
        for (Piece p : pieces) {
            if (results.containsKey(p.stem)) {
                ordered.put(p.stem, results.get(p.stem));
            }
        }
        Calibration.Result r = result = Calibration.overall(ordered);
        TextView t = a.text(resultText(r), 14);
        t.setPadding(a.dp(20), a.dp(10), a.dp(20), a.dp(10));
        t.setTypeface(Typeface.DEFAULT);
        ScrollView sv = new ScrollView(a);
        sv.addView(t);
        AlertDialog.Builder b = new AlertDialog.Builder(a)
                .setTitle(r.offset == null ? "No usable piece" : "Your tap delay: " + String.format(Locale.US,
                        "%+.0f ms", r.offset))
                .setView(sv)
                .setCancelable(false)
                .setNeutralButton("Back to the pieces", (d, w) -> toPieces(0))
                .setNegativeButton("Cancel", (d, w) -> back());
        if (r.ok) {
            b.setPositiveButton("Save", (d, w) -> save());
        } else {
            b.setPositiveButton(r.failing.isEmpty() ? "Repeat all pieces" : "Repeat failing pieces", (d, w) -> repeat());
        }
        dialog = b.show();
    }

    /** Leaves the result for the pieces (all results are kept) and goes to piece `i`. */
    void toPieces(int i) {
        dialog = null;
        result = null;
        select(i);
    }

    /** Takes the failing pieces up again (all of them when none failed): their results are dropped. */
    void repeat() {
        List<String> again = new ArrayList<>(result.failing);
        if (again.isEmpty()) {
            for (Piece p : pieces) {
                again.add(p.stem);
            }
        }
        int first = -1;
        for (int i = 0; i < pieces.size(); i++) {
            if (again.contains(pieces.get(i).stem)) {
                results.remove(pieces.get(i).stem);
                if (first < 0) {
                    first = i;
                }
            }
        }
        toPieces(first);
    }

    void save() {
        dialog = null;
        if (result == null || !result.ok) {
            return;
        }
        String k = key != null ? key : CalibrationStore.key(null);
        try {
            CalibrationStore.put(a.prefs(), k, Calibration.entry(result,
                    LocalDateTime.now(java.time.ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("yyyy-MM-dd'T'HH:mm:ss", Locale.US)), a.appVersion(),
                    device()));
        } catch (Exception e) {
            Toast.makeText(a, "The calibration could not be saved: " + e.getMessage(), Toast.LENGTH_LONG).show();
            return;
        }
        Toast.makeText(a, "Calibration saved: " + offset(result.offset), Toast.LENGTH_LONG).show();
        finish(true);
    }

    /** Cancels the calibration (asks first once something was tapped). */
    void back() {
        dialog = null;
        boolean wasPlaying = playing();
        a.stopPlayer();
        if (wasPlaying) {
            reset();
        }
        if (results.isEmpty() && a.markTimes.isEmpty()) {
            finish(false);
            return;
        }
        dialog = new AlertDialog.Builder(a).setTitle("Tap calibration")
                .setMessage("Cancel the calibration? Its taps are lost.")
                .setPositiveButton("Cancel calibration", (d, w) -> {
                    dialog = null;
                    finish(false);
                })
                .setNegativeButton("Go on", (d, w) -> {
                    dialog = null;
                    if (result != null) {
                        showResult();
                    }
                })
                .setCancelable(false)
                .show();
    }

    /** Leaves the calibration: the song comes back; after a save the screen it was started from (or `then`). */
    void finish(boolean saved) {
        a.stopPlayer();
        if (dialog != null) {
            dialog.dismiss();
            dialog = null;
        }
        a.cal = null;
        a.pcm = songPcm;
        a.sampleRate = songRate;
        a.spec = songSpec;
        a.markTimes.clear();
        a.markTimes.addAll(songTaps);
        a.viewPos = songPos;
        a.dirty = songDirty;
        a.shownCue = -2;
        a.marksChanged();
        if (saved && fromTapScreen) {
            a.openTapScreen();
        } else {
            a.showMain();
        }
        if (saved && then != null) {
            then.run();
        }
    }
}
