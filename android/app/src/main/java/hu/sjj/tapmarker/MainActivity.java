package hu.sjj.tapmarker;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.media.AudioDeviceInfo;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.MediaStore;
import android.text.TextUtils;
import android.util.SparseArray;
import android.view.Gravity;
import android.view.KeyEvent;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.SeekBar;
import android.widget.Spinner;
import android.widget.TextView;
import android.widget.Toast;

import hu.sjj.tapmarker.SongIndex.Cue;
import hu.sjj.tapmarker.SongIndex.Song;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Locale;

/**
 * Phone version of tools/tap_marker.py: downloads the song recordings of the jw.org media API, plays one
 * (optionally slowed down) and logs the time of every tap, compensating the audio output latency. The tap
 * files are named like the desktop ones (sjjm_H_NNN_marks.txt, same line format) and can be shared as one zip.
 * Every audio output is calibrated once before tapping on it (CalibrationFlow); every tap is corrected by the
 * calibrated delay of the output for the song (Calibration.tapOffsetMs), so the tap files hold absolute onsets.
 */
public class MainActivity extends Activity implements Player.Host, TapView.Host {
    private static final String INDEX_JSON = "index.json";
    private static final String START_OVER = "Start over";
    private static final String DELETE = "Delete";
    static final String API = "https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=sjjm"
            + "&fileformat=MP3&alllangs=0&langwritten=H&txtCMSLang=H";
    static final String TAP_LANG = "H";         // language of the recordings and of the tap files (identical in all languages)
    static final String[] LANGS = {"H", "E", "X"};      // jw.org codes of the text languages
    static final String[] LANG_NAMES = {"Hungarian", "English", "German"};
    static final String SONGS_API = "https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=sjjm"
            + "&fileformat=MP3&alllangs=0&langwritten=%1$s&txtCMSLang=%1$s";

    final Handler ui = new Handler(Looper.getMainLooper());
    final List<Song> songs = new ArrayList<>();
    File dir;
    ArrayAdapter<Song> adapter;
    TextView status;
    TextView selected;
    TextView posLabel;
    TextView marksView;
    Button playBtn;
    Button markBtn;
    Button downloadBtn;
    Song current;
    short[] pcm;
    int sampleRate;
    volatile float speed = 1f;
    Player player;
    volatile boolean downloading;
    Spectrogram.Spec spec;
    final List<Double> markTimes = new ArrayList<>();   // seconds in the recording, always ascending
    volatile double[] clickAt = new double[0];          // markTimes in samples, read by the player thread
    volatile boolean clickOn = true;
    boolean dirty;                                      // marks changed since they were last written
    volatile String outputKey;                          // CalibrationStore.key of the routed output (null: not known yet)
    volatile CalibrationFlow cal;                       // the running tap calibration (null: none)
    boolean calLoading;                                 // the calibration pieces are being decoded
    final List<Long> runTapUptimes = new ArrayList<>(); // event times (uptimeMillis) of the taps of this playback
    final List<Double> runTapTimes = new ArrayList<>(); // ... and their times in the recording
    static final long ROUTE_GRACE_MS = 1000;            // taps this long before an output change are dropped
    int scope;                                          // what shift / delete act on: 0 one tap, 1 it and the later ones, 2 all
    static final String[] SCOPES = {"this", "this+next", "all"};
    Button scopeBtn;
    Button clickBtn;
    double viewPos;                 // seconds, last audible position shown on the tap screen
    View rootView;
    FrameLayout tapScreen;
    TapView tapView;
    Button tapPlayBtn;
    boolean inTapScreen;
    String lang = TAP_LANG;                                 // language of the titles and of the lyrics
    Spinner langSpin;
    final SparseArray<String> titles = new SparseArray<>();       // song number -> title in `lang`
    final SparseArray<Long> docids = new SparseArray<>();         // song number -> docid of its web page in `lang`
    final SparseArray<List<Cue>> cues = new SparseArray<>();      // song number -> paragraph markers in `lang`
    List<Cue> curCues = new ArrayList<>();              // markers of the open song, ascending
    Map<Long, String> curText = new HashMap<>();        // paragraph id -> printed text of the open song
    LinearLayout bottomPanel;                           // lyrics of three paragraphs + progress bar
    TextView prevTv;
    TextView curTv;
    TextView nextTv;
    int shownCue = -2;                                  // index of the paragraph shown as current, -2 = redraw
    SeekBar progress;               // position in the song at the bottom of the tap screen
    boolean seeking;
    boolean seekWasPlaying;
    static final int PROGRESS_MAX = 10000;
    static final int PROGRESS_H_DP = 44;

    // --- UI ----------------------------------------------------------------------------------------

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        dir = new File(getExternalFilesDir(null), "mp3");
        dir.mkdirs();
        String saved = getPreferences(MODE_PRIVATE).getString("lang", TAP_LANG);
        lang = java.util.Arrays.asList(LANGS).contains(saved) ? saved : TAP_LANG;

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(dp(10), dp(30), dp(10), dp(10));
        root.setFitsSystemWindows(true);

        LinearLayout top = row();
        downloadBtn = button("Download", v -> startDownload());
        Button zipBtn = button("Tap files zip", v -> shareZip());
        top.addView(downloadBtn, weight());
        top.addView(zipBtn, weight());
        top.addView(button("Import (zip)", v -> pickZip()), weight());
        root.addView(top);

        LinearLayout lr = row();
        lr.addView(text("Language:", 14));
        langSpin = new Spinner(this);
        langSpin.setAdapter(new ArrayAdapter<>(this, android.R.layout.simple_spinner_dropdown_item, LANG_NAMES));
        langSpin.setSelection(java.util.Arrays.asList(LANGS).indexOf(lang));
        langSpin.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View v, int pos, long id) {
                setLang(LANGS[pos]);
            }

            public void onNothingSelected(AdapterView<?> parent) {
                // intentionally empty: the language stays as it is when nothing is selected
            }
        });
        lr.addView(langSpin, weight());
        lr.addView(button("Calibration", v -> showCalibrations()));
        root.addView(lr);

        status = text("", 13);
        root.addView(status);

        ListView list = new ListView(this);
        adapter = new ArrayAdapter<Song>(this, android.R.layout.simple_list_item_1, songs) {
            @Override
            public View getView(int pos, View convert, ViewGroup parent) {
                TextView t = (TextView) super.getView(pos, convert, parent);
                Song s = getItem(pos);
                boolean have = file(s).exists();
                t.setText((marksFile(s).exists() ? "✓  " : "     ") + s.n + ". " + titleOf(s)
                        + (have ? "" : "  (not downloaded)"));
                t.setTextColor(have ? Color.BLACK : Color.GRAY);
                t.setTextSize(15);
                return t;
            }
        };
        list.setAdapter(adapter);
        list.setOnItemClickListener((p, v, pos, id) -> select(songs.get(pos)));
        root.addView(list, new LinearLayout.LayoutParams(-1, 0, 1f));

        selected = text("(no song selected)", 16);
        selected.setTypeface(null, android.graphics.Typeface.BOLD);
        root.addView(selected);

        LinearLayout ctl = row();
        playBtn = button("Play", v -> togglePlay());
        playBtn.setEnabled(false);
        Button saveBtn = button("Save", v -> saveMarks(false));
        posLabel = text("00:00.000", 16);
        ctl.addView(playBtn, weight());
        ctl.addView(saveBtn, weight());
        ctl.addView(posLabel, weight());
        root.addView(ctl);

        LinearLayout sp = row();
        sp.addView(text("Speed:", 14));
        SeekBar bar = new SeekBar(this);
        bar.setMax(18);   // 0.1 .. 1.0 in steps of 0.05
        bar.setProgress(18);
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int p, boolean user) {
                speed = 0.1f + 0.05f * p;
                status.setText(String.format(Locale.US, "Speed: %.2f", speed));
            }

            public void onStartTrackingTouch(SeekBar s) {
                // intentionally empty: the speed is applied in onProgressChanged
            }

            public void onStopTrackingTouch(SeekBar s) {
                // intentionally empty: the speed is applied in onProgressChanged
            }
        });
        sp.addView(bar, weight());
        root.addView(sp);

        marksView = text("", 12);
        marksView.setTypeface(android.graphics.Typeface.MONOSPACE);
        root.addView(marksView);

        markBtn = new Button(this);
        markBtn.setText("TAP (full screen)");
        markBtn.setTextSize(22);
        markBtn.setEnabled(false);
        markBtn.setOnClickListener(v -> showTapScreen());
        root.addView(markBtn, new LinearLayout.LayoutParams(-1, 0, 1.2f));
        rootView = root;
        setContentView(root);

        loadCachedIndex();
        ui.post(this::tick);
    }

    @Override
    public boolean onKeyDown(int code, KeyEvent e) {
        if (code == KeyEvent.KEYCODE_VOLUME_DOWN || code == KeyEvent.KEYCODE_VOLUME_UP) {
            if (e.getRepeatCount() == 0) {
                if (cal != null && player == null) {
                    cal.start();                // a stopped calibration piece starts (like Space on the PC)
                } else {
                    mark(e.getEventTime());
                }
            }
            return true;
        }
        return super.onKeyDown(code, e);
    }

    @Override
    public void onBackPressed() {
        if (cal != null) {
            cal.back();
        } else if (inTapScreen) {
            showMain();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onPause() {
        stopPlayer();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        stopPlayer();
        super.onDestroy();
    }

    @Override
    public int dp(int v) {
        return (int) (v * getResources().getDisplayMetrics().density);
    }

    LinearLayout row() {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        return r;
    }

    LinearLayout.LayoutParams weight() {
        return new LinearLayout.LayoutParams(0, -2, 1f);
    }

    TextView text(String s, int size) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(size);
        t.setTextColor(Color.BLACK);
        return t;
    }

    Button button(String s, View.OnClickListener l) {
        Button b = new Button(this);
        b.setText(s);
        b.setOnClickListener(l);
        return b;
    }

    void say(String s) {
        ui.post(() -> status.setText(s));
    }

    // --- files and the song list ---------------------------------------------------------------------

    File file(Song s) {
        return new File(dir, s.stem() + ".mp3");
    }

    File marksFile(Song s) {
        return new File(dir, s.stem() + "_marks.txt");
    }

    void loadCachedIndex() {
        File f = new File(getFilesDir(), INDEX_JSON);
        if (!f.exists()) {
            say("Press Download: it fetches the song list and downloads the recordings.");
            return;
        }
        try {
            setIndex(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
        } catch (Exception e) {
            say("Could not read the saved list: " + e.getMessage());
        }
    }

    void setIndex(String json) throws Exception {
        setIndex(SongIndex.parseSongs(json));
    }

    /**
     * Shows `list` as the song list (with the titles and markers of the current language). UI thread: the count is
     * shown at once, not queued behind the messages a running download has posted meanwhile.
     */
    void setIndex(List<Song> list) {
        songs.clear();
        songs.addAll(list);
        loadLangIndex();
        adapter.notifyDataSetChanged();
        status.setText(songs.size() + " songs in the list.");
    }

    String titleOf(Song s) {
        String t = titles.get(s.n);
        // the API titles already start with the song number
        return (t != null ? t : s.title).replaceFirst("^\\d+\\.\\s*", "");
    }

    String langName(String lg) {
        return LANG_NAMES[java.util.Arrays.asList(LANGS).indexOf(lg)];
    }

    File indexFile(String lg) {
        return new File(getFilesDir(), lg.equals(TAP_LANG) ? INDEX_JSON : "index_" + lg + ".json");
    }

    /** Reads the cached song list of the current language: titles and the paragraph markers of every song. */
    void loadLangIndex() {
        titles.clear();
        cues.clear();
        docids.clear();
        File f = indexFile(lang);
        if (!f.exists()) {
            return;
        }
        try {
            SongIndex.parseLang(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8), lang, titles, cues, docids);
        } catch (Exception e) {
            say("Could not read the " + langName(lang) + " list: " + e.getMessage());
        }
    }

    void setLang(String lg) {
        if (lg.equals(lang)) {
            return;
        }
        lang = lg;
        getPreferences(MODE_PRIVATE).edit().putString("lang", lg).apply();
        loadLangIndex();
        adapter.notifyDataSetChanged();
        if (!indexFile(lg).exists()) {
            say("Press Download to fetch the " + langName(lg) + " titles and texts.");
        }
        reloadText();
    }

    /** Loads the paragraph texts of the open song in the current language (off the UI thread). */
    void reloadText() {
        final Song s = current;
        if (s == null) {
            return;
        }
        final String lg = lang;
        new Thread(() -> {
            Map<Long, String> m = loadText(s.n, lg);
            ui.post(() -> {
                if (current == s && lg.equals(lang)) {
                    curText = m;
                    List<Cue> l = cues.get(s.n);
                    curCues = l != null ? l : new ArrayList<>();
                    shownCue = -2;
                }
            });
        }).start();
    }

    /** {meps paragraph id: text} of song `n` in language `lg`: the cached web page lines, fetched when missing. */
    Map<Long, String> loadText(int n, String lg) {
        Long docid = lg.equals(lang) ? docids.get(n) : null;
        return WebText.loadOrFetch(getFilesDir(), lg, n, docid != null ? docid : 0);
    }

    /** Caches the missing song texts of language `lg` (EPUB; pages for songs it lacks); returns the error or null. */
    String tryDownloadTexts(String lg) throws InterruptedException {
        SparseArray<Long> ids = new SparseArray<>();          // read here: `docids` belongs to the UI thread
        try {
            SongIndex.parseLang(new String(Files.readAllBytes(indexFile(lg).toPath()), StandardCharsets.UTF_8), lg,
                    new SparseArray<>(), new SparseArray<>(), ids);
        } catch (Exception e) {
            return "no list: " + e.getMessage();
        }
        return WebText.downloadAll(getFilesDir(), lg, langName(lg), ids, this::say);
    }

    void startDownload() {
        if (downloading) {
            return;
        }
        downloading = true;
        downloadBtn.setEnabled(false);
        langSpin.setEnabled(false);
        final String lg = lang;
        new Thread(() -> {
            try {
                List<Song> list = fetchIndexes(lg);
                if (list.isEmpty()) {
                    return;                             // an invalid list: reported, nothing to download
                }
                String jwError = tryDownloadTexts(lg);
                ui.post(this::reloadText);
                int[] counts = downloadSongs(list);
                int done = counts[0];
                int failed = counts[1];
                say("Done: " + done + " songs downloaded" + (failed > 0 ? ", failed: " + failed : "")
                        + (jwError != null ? "; texts: " + jwError : "") + ".");
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
                say("Download interrupted.");
            } catch (Exception e) {
                say("Download error: " + e.getMessage());
            } finally {
                downloading = false;
                ui.post(() -> {
                    downloadBtn.setEnabled(true);
                    langSpin.setEnabled(true);
                    adapter.notifyDataSetChanged();
                });
            }
        }).start();
    }

    /**
     * Fetches the song list (and the list of language `lg`) and shows it; returns the songs to download (parsed here,
     * since `songs` belongs to the UI thread), or an empty list after reporting an invalid list.
     */
    private List<Song> fetchIndexes(String lg) throws Exception {
        say("Fetching the list...");
        String json = new String(readAll(open(API)), StandardCharsets.UTF_8);
        Files.write(new File(getFilesDir(), INDEX_JSON).toPath(), json.getBytes(StandardCharsets.UTF_8));
        List<Song> list;
        try {
            list = SongIndex.parseSongs(json);
        } catch (Exception e) {
            say("Invalid list: " + e.getMessage());
            return Collections.emptyList();
        }
        ui.post(() -> setIndex(list));
        if (!lg.equals(TAP_LANG)) {
            say("Fetching the " + langName(lg) + " list...");
            String lj = new String(readAll(open(String.format(Locale.US, SONGS_API, lg))), StandardCharsets.UTF_8);
            Files.write(indexFile(lg).toPath(), lj.getBytes(StandardCharsets.UTF_8));
            ui.post(() -> {
                loadLangIndex();
                adapter.notifyDataSetChanged();
            });
        }
        return list;
    }

    /** Downloads the missing recordings of the given songs; returns {done, failed}. */
    private int[] downloadSongs(List<Song> todo) {
        int done = 0;
        int failed = 0;
        for (Song s : todo) {
            File f = file(s);
            if (f.exists() && f.length() == s.size) {
                done++;
                continue;
            }
            say(String.format(Locale.US, "Downloading: song %d (%d/%d)", s.n, done + failed + 1, todo.size()));
            try {
                downloadSong(s, f);
                done++;
                ui.post(adapter::notifyDataSetChanged);
            } catch (Exception e) {
                failed++;
            }
        }
        return new int[] {done, failed};
    }

    private void downloadSong(Song s, File f) throws java.io.IOException, java.security.NoSuchAlgorithmException {
        File part = new File(dir, s.stem() + ".part");
        try (InputStream in = open(s.url).getInputStream(); OutputStream out = new FileOutputStream(part)) {
            copy(in, out);
        }
        if (part.length() != s.size || (!s.md5.isEmpty() && !md5(part).equalsIgnoreCase(s.md5))) {
            Files.deleteIfExists(part.toPath());
            throw new IOException("size/checksum mismatch");
        }
        Files.move(part.toPath(), f.toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
        c.setRequestProperty("User-Agent", "Mozilla/5.0 (personal use; sjj-rocksmith)");
        c.setConnectTimeout(30000);
        c.setReadTimeout(60000);
        return c;
    }

    static void copy(InputStream in, OutputStream out) throws IOException {
        byte[] buf = new byte[1 << 16];
        int r;
        while ((r = in.read(buf)) > 0) {
            out.write(buf, 0, r);
        }
    }

    static byte[] readAll(HttpURLConnection c) throws IOException {
        try (InputStream in = c.getInputStream()) {
            java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
            byte[] buf = new byte[1 << 14];
            int r;
            while ((r = in.read(buf)) > 0) {
                bo.write(buf, 0, r);
            }
            return bo.toByteArray();
        }
    }

    static String md5(File f) throws IOException, NoSuchAlgorithmException {
        MessageDigest md = MessageDigest.getInstance("MD5");
        try (InputStream in = new FileInputStream(f)) {
            byte[] buf = new byte[1 << 16];
            int r;
            while ((r = in.read(buf)) > 0) {
                md.update(buf, 0, r);
            }
        }
        StringBuilder sb = new StringBuilder();
        for (byte x : md.digest()) {
            sb.append(String.format("%02x", x));
        }
        return sb.toString();
    }

    // --- loading a song ------------------------------------------------------------------------------

    void select(Song s) {
        if (!file(s).exists()) {
            Toast.makeText(this, "This song is not downloaded yet.", Toast.LENGTH_SHORT).show();
            return;
        }
        stopPlayer();                       // also writes the marks of the previous song
        playBtn.setEnabled(false);
        markBtn.setEnabled(false);
        selected.setText("Loading: " + s.n + ". " + titleOf(s) + " ...");
        new Thread(() -> {
            try {
                Mp3Decoder.Decoded d = Mp3Decoder.decode(file(s));
                Spectrogram.Spec sp = Spectrogram.spectrogram(d.pcm, d.sampleRate);
                final String lg = lang;
                Map<Long, String> txt = loadText(s.n, lg);
                ui.post(() -> {
                    current = s;
                    spec = sp;
                    pcm = d.pcm;
                    sampleRate = d.sampleRate;
                    loadMarks(s);
                    curText = txt;
                    List<Cue> cl = cues.get(s.n);
                    curCues = cl != null ? cl : new ArrayList<>();
                    shownCue = -2;
                    if (!lg.equals(lang)) {
                        reloadText();               // the language was changed while the song was loading
                    }
                    selected.setText("Ready: " + s.n + ". " + titleOf(s));
                    playBtn.setEnabled(true);
                    markBtn.setEnabled(true);
                    if (!markTimes.isEmpty()) {
                        askResume();
                    }
                });
            } catch (Exception e) {
                ui.post(() -> selected.setText("Could not open: " + e.getMessage()));
            }
        }).start();
    }

    /** The song already has taps: continue after the last one, start again (drops them) or just edit them. */
    void askResume() {
        new AlertDialog.Builder(this)
                .setTitle("Song " + current.n + ": " + markTimes.size() + " taps")
                .setMessage("Last tap: " + Marks.fmt(markTimes.get(markTimes.size() - 1)))
                .setPositiveButton("Continue", (d, w) -> resume(false))
                .setNegativeButton(START_OVER, (d, w) -> restart(false))
                .setNeutralButton("Edit", null)
                .show();
    }

    /** Puts the playback position two seconds before the last tap; `play` also starts the playback. */
    void resume(boolean play) {
        if (!markTimes.isEmpty()) {
            viewPos = Math.max(0, markTimes.get(markTimes.size() - 1) - 2);
        }
        if (play) {
            startPlay();
        }
    }

    /** Drops every tap and goes back to the start (after a confirmation when there are taps). */
    void restart(boolean play) {
        Runnable go = () -> {
            stopPlayer();
            markTimes.clear();
            dirty = true;
            viewPos = 0;
            marksChanged();
            if (play) {
                startPlay();
            }
        };
        if (markTimes.isEmpty()) {
            go.run();
            return;
        }
        new AlertDialog.Builder(this).setTitle(START_OVER)
                .setMessage("All " + markTimes.size() + " taps will be deleted. Are you sure?")
                .setPositiveButton(DELETE, (d, w) -> go.run())
                .setNegativeButton("Cancel", null).show();
    }

    // --- playback ------------------------------------------------------------------------------------

    @Override
    public double duration() {
        return sampleRate > 0 && pcm != null ? pcm.length / (double) sampleRate : 0;
    }

    void togglePlay() {
        if (player != null) {
            stopPlayer();
        } else {
            startPlay();
        }
    }

    /** Plays from the current position (viewPos): the start of a new song, where it was stopped, or a dragged position. */
    void startPlay() {
        if (player != null || pcm == null) {
            return;
        }
        if (viewPos >= duration() - 0.3) {
            viewPos = 0;
        }
        runTapUptimes.clear();
        runTapTimes.clear();
        player = new Player(this, pcm, sampleRate, viewPos * sampleRate);
        player.start();
        setPlayLabel();
    }

    void stopPlayer() {
        if (player != null) {
            viewPos = player.heard(System.nanoTime()) / sampleRate;
            player.running = false;
            player = null;
        }
        setPlayLabel();
        persist(true);
    }

    void setPlayLabel() {
        String label = player != null ? "Stop" : "Play";
        if (playBtn != null) {
            playBtn.setText(label);
        }
        if (tapPlayBtn != null) {
            tapPlayBtn.setText(label);
        }
        CalibrationFlow c = cal;
        if (c != null) {
            c.show();
        }
    }

    // --- TapView.Host: what the tap view reads from the activity ---

    @Override
    public Player player() {
        return player;
    }

    @Override
    public CalibrationFlow cal() {
        return cal;
    }

    @Override
    public double viewPos() {
        return viewPos;
    }

    @Override
    public void setViewPos(double pos) {
        viewPos = pos;
    }

    @Override
    public List<Double> markTimes() {
        return markTimes;
    }

    @Override
    public Spectrogram.Spec spec() {
        return spec;
    }

    @Override
    public int sampleRate() {
        return sampleRate;
    }

    // --- Player.Host: what the player thread reads from the activity (all volatile fields) ---

    @Override
    public Handler handler() {
        return ui;
    }

    @Override
    public boolean calibrating() {
        return cal != null;
    }

    @Override
    public float playSpeed() {
        return speed;
    }

    @Override
    public double[] clickTimes() {
        return clickAt;
    }

    @Override
    public boolean clickEnabled() {
        return clickOn;
    }

    @Override
    public void onPlayerEnded(Player p, boolean reachedEnd) {
        if (player == p) {
            player = null;
            if (reachedEnd) {
                viewPos = 0;
            }
            setPlayLabel();
            if (cal != null) {
                cal.ended(reachedEnd);
            } else {
                persist(true);
            }
        }
    }

    void tick() {
        Player p = player;
        if (p != null && p.running) {
            viewPos = p.heard(System.nanoTime()) / sampleRate;
        }
        posLabel.setText(Marks.fmt(viewPos));
        updateLyrics();
        if (progress != null && !seeking && duration() > 0) {
            progress.setProgress((int) Math.round(Math.min(1, viewPos / duration()) * PROGRESS_MAX));
        }
        CalibrationFlow c = cal;
        if (c != null) {
            c.tick();
        }
        ui.postDelayed(this::tick, 100);
    }

    /** Shows the previous, the current (last marker at or before the position) and the next paragraph. */
    void updateLyrics() {
        if (prevTv == null) {
            return;
        }
        int idx = -1;
        for (int i = 0; i < curCues.size(); i++) {
            if (curCues.get(i).start <= viewPos) {
                idx = i;
            } else {
                break;
            }
        }
        if (idx == shownCue) {
            return;
        }
        shownCue = idx;
        if (curCues.isEmpty() || curText.isEmpty()) {
            prevTv.setText("");
            curTv.setText(!curText.isEmpty()           // here: no cues (the text exists) or no text
                    ? "(the media API has no paragraph sync data for this song)"
                    : "(no lyrics for this song: press Download)");
            nextTv.setText("");
            return;
        }
        prevTv.setText(cueText(idx - 1));
        curTv.setText(cueText(idx));
        nextTv.setText(cueText(idx + 1));
    }

    String cueText(int i) {
        if (i < 0 || i >= curCues.size()) {
            return "";
        }
        String t = curText.get(curCues.get(i).pid);
        return t != null ? t : "";
    }

    TextView lyricLine(int size, int color, boolean bold) {
        TextView t = text("", size);
        t.setTextColor(color);
        t.setTypeface(null, bold ? Typeface.BOLD : Typeface.NORMAL);
        t.setLines(2);
        t.setEllipsize(TextUtils.TruncateAt.END);
        t.setPadding(dp(10), 0, dp(10), 0);
        return t;
    }

    @Override
    public int panelHeight() {
        CalibrationFlow c = cal;
        View panel = c != null ? c.bottom : bottomPanel;
        return panel != null && panel.getHeight() > 0 ? panel.getHeight() : dp(PROGRESS_H_DP);
    }

    // --- marks ---------------------------------------------------------------------------------------

    /** `eventUptime` is the uptimeMillis timestamp of the touch / key event: the time of the press itself. */
    @Override
    public void mark(long eventUptime) {
        Player p = player;
        if (p == null || !p.running) {
            return;
        }
        long nano = System.nanoTime() - (SystemClock.uptimeMillis() - eventUptime) * 1_000_000L;
        nano -= Math.round(tapOffsetMs(p) * 1e6);       // the user's own delay on this output (wall clock)
        double t = p.heard(nano) / sampleRate;
        if (!Marks.insert(markTimes, t)) {
            return;                 // within 20 ms of an existing tap: a double tap, not a new one
        }
        runTapUptimes.add(eventUptime);
        runTapTimes.add(t);
        dirty = true;
        marksChanged();
    }

    // --- the audio output and the tap calibration ------------------------------------------------------

    /**
     * The calibrated tap delay (ms, positive = the user taps late) for the open song on the output the player plays
     * on; 0 during a calibration (its taps are raw) or without a stored calibration.
     */
    double tapOffsetMs(Player p) {
        if (cal != null) {
            return 0;
        }
        String key = p.key != null ? p.key : outputKey;
        JSONObject entry = key != null ? CalibrationStore.get(prefs(), key) : null;
        Song s = current;
        Double score = s != null ? CalibrationFlow.songScores(this).get(s.n) : null;
        return Calibration.tapOffsetMs(entry, score);
    }

    SharedPreferences prefs() {
        return getPreferences(MODE_PRIVATE);
    }

    String appVersion() {
        try {
            String v = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            return v != null ? v : "unknown";
        } catch (Exception e) {
            return "unknown";
        }
    }

    boolean hasCalibration(String key) {
        return CalibrationStore.get(prefs(), key) != null;
    }

    /** Before the tap screen: the known output has no calibration, or (output not known yet) none is stored at all. */
    boolean needsCalibration() {
        String k = outputKey;
        return k != null ? !hasCalibration(k) : CalibrationStore.load(prefs()).length() == 0;
    }

    /** The player `p` is routed to device `d` (null: not known, ignored). */
    @Override
    public void routedTo(Player p, AudioDeviceInfo d) {
        if (d != null) {
            routed(p, CalibrationStore.key(d));
        }
    }

    /**
     * Remembers the output the player plays on (calibrations are stored per output, CalibrationStore). During a
     * calibration the flow decides. For a song: an output change during playback stops it and drops the taps of the
     * last ROUTE_GRACE_MS (they may have been made on the new output); an output without a calibration stops the
     * playback and starts the calibration.
     */
    void routed(Player p, String key) {
        String prev = p.key;
        p.key = key;
        outputKey = key;
        if (player != p || !p.running || key.equals(prev)) {
            return;
        }
        if (cal != null) {
            cal.routed(key);
            return;
        }
        int dropped = 0;
        if (prev != null) {
            dropped = dropRecentTaps();
            stopPlayer();
        }
        if (!hasCalibration(key)) {
            stopPlayer();
            startCalibration(null, "The audio output " + key + " has no tap calibration yet: calibrate it first.");
        } else if (prev != null) {
            Toast.makeText(this, "The audio output changed to " + key + ": playback stopped"
                    + (dropped > 0 ? ", the last " + dropped + " taps removed." : "."), Toast.LENGTH_LONG).show();
        }
    }

    /** Removes the taps of this playback made within ROUTE_GRACE_MS before now; returns how many. */
    int dropRecentTaps() {
        long from = SystemClock.uptimeMillis() - ROUTE_GRACE_MS;
        int n = 0;
        for (int i = 0; i < runTapUptimes.size(); i++) {
            if (runTapUptimes.get(i) >= from && markTimes.remove(runTapTimes.get(i))) {
                n++;
            }
        }
        if (n > 0) {
            dirty = true;
            marksChanged();
        }
        return n;
    }

    /**
     * Loads the calibration pieces (worker thread) and puts the calibration screen up; `then` runs after a saved
     * calibration (null: back to the screen it was started from), `why` is shown first (null: nothing).
     */
    void startCalibration(Runnable then, String why) {
        if (cal != null || calLoading) {
            return;
        }
        stopPlayer();                           // also writes the taps of the open song
        calLoading = true;
        final boolean fromTap = inTapScreen;
        if (why != null) {
            Toast.makeText(this, why, Toast.LENGTH_LONG).show();
        }
        say("Loading the calibration pieces...");
        new Thread(() -> {
            try {
                List<CalibrationFlow.Piece> m = CalibrationFlow.material(this);
                ui.post(() -> {
                    calLoading = false;
                    say("");
                    cal = new CalibrationFlow(this, m, then, fromTap);
                    cal.open();
                });
            } catch (Exception e) {
                ui.post(() -> {
                    calLoading = false;
                    say("The calibration pieces cannot be loaded: " + e.getMessage());
                });
            }
        }).start();
    }

    static String fmtMs(double v) {
        return String.format(Locale.US, "%+.1f ms", v);
    }

    /** The stored calibrations (one per output) and a button that calibrates the current output. */
    void showCalibrations() {
        JSONObject store = CalibrationStore.load(prefs());
        StringBuilder sb = new StringBuilder("Taps are made late (or early) by an amount that depends on you and on "
                + "the audio output. Every output is calibrated once; the app asks for it when the output has none. "
                + "The taps of songs are saved corrected with the calibration of their output."
                + "\n\nCurrent output: " + (outputKey != null ? outputKey : "known once something plays") + "\n");
        List<String> keys = new ArrayList<>();
        for (java.util.Iterator<String> it = store.keys(); it.hasNext(); ) {
            keys.add(it.next());
        }
        Collections.sort(keys);
        for (String k : keys) {
            JSONObject e = store.optJSONObject(k);
            if (e == null) {
                continue;
            }
            sb.append("\n").append(k.equals(outputKey) ? "▶ " : "").append(k).append("\n   tap delay ")
                    .append(e.isNull("offset_ms") ? "-" : fmtMs(e.optDouble("offset_ms")))
                    .append(e.isNull("se_ms") ? "" : String.format(Locale.US, ", SE %.1f ms", e.optDouble("se_ms")))
                    .append(", ").append(e.optString("date", "")).append('\n');
        }
        if (keys.isEmpty()) {
            sb.append("\nNo calibration yet.");
        }
        new AlertDialog.Builder(this).setTitle("Tap calibrations").setMessage(sb.toString())
                .setPositiveButton("Calibrate", (d, w) -> startCalibration(null, null))
                .setNegativeButton("Close", null).show();
    }

    @Override
    public String markText(int i) {
        return Marks.markText(markTimes, i);
    }

    /** After every change of the tap list: refresh the click times and the texts. */
    void marksChanged() {
        double[] c = new double[markTimes.size()];
        for (int i = 0; i < c.length; i++) {
            c[i] = markTimes.get(i) * sampleRate;
        }
        clickAt = cal != null ? new double[0] : c;     // no click at taps during a calibration
        StringBuilder sb = new StringBuilder();
        for (int i = Math.max(0, markTimes.size() - 3); i < markTimes.size(); i++) {
            sb.append(markText(i)).append('\n');
        }
        marksView.setText(markTimes.size() + " taps\n" + sb);
    }

    void loadMarks(Song s) {
        viewPos = 0;                    // Marks.load clears markTimes first
        dirty = false;
        try {
            Marks.load(marksFile(s), markTimes);
        } catch (Exception e) {
            Toast.makeText(this, "Could not read the taps: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
        marksChanged();
    }

    /** Writes the tap file (deletes it when no tap is left); `auto` only when something changed. */
    void persist(boolean auto) {
        if (current == null || cal != null || (auto && !dirty)) {
            return;                             // the taps of a calibration piece are never written
        }
        try {
            Marks.save(marksFile(current), markTimes);
            dirty = false;
            adapter.notifyDataSetChanged();
            selected.setText("Ready: " + current.n + ". " + titleOf(current) + "   (saved, " + markTimes.size()
                    + " taps)");
        } catch (Exception e) {
            Toast.makeText(this, "Save error: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }

    void saveMarks(boolean auto) {
        persist(auto);
        if (!auto && current != null) {
            Toast.makeText(this, markTimes.size() + " taps saved.", Toast.LENGTH_SHORT).show();
        }
    }

    // --- editing the taps (playback stopped) -----------------------------------------------------------

    /** The tap nearest to the position line (within half a second), or -1. */
    @Override
    public int selectedMark() {
        return Marks.selected(markTimes, viewPos);
    }

    /** {first, last} index the current scope acts on, or an empty array (with a hint) when no tap is under the line. */
    int[] scopeRange() {
        if (player != null) {
            Toast.makeText(this, "Editing works only while playback is stopped.", Toast.LENGTH_SHORT).show();
            return new int[0];
        }
        if (markTimes.isEmpty()) {
            return new int[0];
        }
        int[] r = Marks.range(markTimes, selectedMark(), scope);
        if (r.length == 0) {
            Toast.makeText(this, "Drag the view so that a tap lies on the green line.", Toast.LENGTH_SHORT).show();
            return new int[0];
        }
        return r;
    }

    /** Moves the taps of the scope by `ms` (never past the neighbouring tap or the ends of the song). */
    void shiftMarks(int ms) {
        int[] r = scopeRange();
        if (r.length == 0) {
            return;
        }
        int sel = selectedMark();
        Marks.shift(markTimes, r, ms, duration());
        if (sel >= 0) {
            viewPos = markTimes.get(sel);         // the moved tap stays under the line
        }
        dirty = true;
        marksChanged();
        persist(true);
    }

    void deleteMarks() {
        int[] r = scopeRange();
        if (r.length == 0) {
            return;
        }
        Runnable go = () -> {
            markTimes.subList(r[0], r[1] + 1).clear();
            if (scope != 0) {
                viewPos = r[0] > 0 ? markTimes.get(r[0] - 1) : 0;   // ready to continue after the last remaining tap
            }
            dirty = true;
            marksChanged();
            persist(true);
        };
        if (scope == 0) {
            go.run();
            return;
        }
        new AlertDialog.Builder(this).setTitle(DELETE)
                .setMessage((r[1] - r[0] + 1) + " taps will be deleted. Are you sure?")
                .setPositiveButton(DELETE, (d, w) -> go.run())
                .setNegativeButton("Cancel", null).show();
    }

    /** Moves the position line to the previous (dir < 0) or next tap. */
    void jump(int dir) {
        if (player != null) {
            return;
        }
        double target = Marks.jumpTarget(markTimes, viewPos, dir);
        if (target >= 0) {
            viewPos = target;
        }
    }

    // --- tap screen with a scrolling spectrogram ------------------------------------------------------

    Button small(String text, View.OnClickListener l) {
        Button b = button(text, l);
        b.setTextSize(12);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinHeight(0);
        b.setMinimumHeight(dp(40));
        b.setPadding(dp(8), 0, dp(8), 0);
        return b;
    }

    /** Opens the tap screen; an output without a calibration is calibrated first. */
    void showTapScreen() {
        if (needsCalibration()) {
            startCalibration(this::openTapScreen, outputKey != null
                    ? "The audio output " + outputKey + " has no tap calibration yet: calibrate it first."
                    : "Before the first tapping the taps are calibrated: tap four short pieces.");
            return;
        }
        openTapScreen();
    }

    /** Full screen without the system bars. */
    void immersive(View content) {
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY
                | View.SYSTEM_UI_FLAG_LAYOUT_STABLE);
        setContentView(content);
    }

    void openTapScreen() {
        if (tapScreen == null) {
            buildTapScreen();
        }
        inTapScreen = true;
        immersive(tapScreen);
        setPlayLabel();
    }

    private void buildTapScreen() {
        tapScreen = new FrameLayout(this);
        tapView = new TapView(this, this);
        tapScreen.addView(tapView, new FrameLayout.LayoutParams(-1, -1));
        tapScreen.addView(buildTapBar(), new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START));
        progress = buildProgressBar();
        bottomPanel = new LinearLayout(this);
        bottomPanel.setOrientation(LinearLayout.VERTICAL);
        bottomPanel.setBackgroundColor(Color.argb(140, 0, 0, 0));
        prevTv = lyricLine(14, Color.rgb(170, 170, 170), false);
        curTv = lyricLine(17, Color.WHITE, true);
        nextTv = lyricLine(14, Color.rgb(170, 170, 170), false);
        bottomPanel.addView(prevTv);
        bottomPanel.addView(curTv);
        bottomPanel.addView(nextTv);
        bottomPanel.addView(progress, new LinearLayout.LayoutParams(-1, dp(PROGRESS_H_DP)));
        tapScreen.addView(bottomPanel, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
        shownCue = -2;
    }

    private LinearLayout buildTapBar() {
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.VERTICAL);
        bar.setPadding(dp(6), dp(14), dp(6), dp(4));
        bar.setBackgroundColor(Color.argb(110, 0, 0, 0));
        LinearLayout r1 = row();
        r1.addView(small("◀ Back", v -> showMain()));
        tapPlayBtn = small("Play", v -> togglePlay());
        r1.addView(tapPlayBtn);
        r1.addView(small("Save", v -> saveMarks(false)));
        clickBtn = small("Click: on", v -> {
            clickOn = !clickOn;
            clickBtn.setText(clickOn ? "Click: on" : "Click: off");
        });
        r1.addView(clickBtn);
        LinearLayout r2 = row();
        r2.addView(small("Continue", v -> {
            if (player == null) {
                resume(true);
            }
        }));
        r2.addView(small(START_OVER, v -> restart(true)));
        r2.addView(small("⏮", v -> jump(-1)));
        r2.addView(small("⏭", v -> jump(1)));
        r2.addView(small(DELETE, v -> deleteMarks()));
        LinearLayout r3 = row();
        scopeBtn = small("Scope: " + SCOPES[scope], v -> {
            scope = (scope + 1) % SCOPES.length;
            scopeBtn.setText("Scope: " + SCOPES[scope]);
        });
        r3.addView(scopeBtn);
        for (int ms : new int[]{-50, -10, 10, 50}) {
            r3.addView(small((ms > 0 ? "+" : "−") + Math.abs(ms), v -> shiftMarks(ms)));
        }
        bar.addView(r1);
        bar.addView(r2);
        bar.addView(r3);
        return bar;
    }

    private SeekBar buildProgressBar() {
        SeekBar bar = new SeekBar(this);
        bar.setMax(PROGRESS_MAX);
        bar.setPadding(dp(16), dp(8), dp(16), dp(14));
        bar.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar s, int p, boolean user) {
                if (user) {
                    viewPos = duration() * p / PROGRESS_MAX;
                }
            }

            public void onStartTrackingTouch(SeekBar s) {
                seeking = true;
                seekWasPlaying = player != null;
                stopPlayer();                   // also stores the heard position, overridden while dragging
            }

            public void onStopTrackingTouch(SeekBar s) {
                seeking = false;
                if (seekWasPlaying) {
                    startPlay();
                }
            }
        });
        return bar;
    }

    void showMain() {
        inTapScreen = false;
        getWindow().getDecorView().setSystemUiVisibility(0);
        setContentView(rootView);
        setPlayLabel();
    }

    // --- import: a zip of tap files replaces the app's own ---------------------------------------------

    static final int PICK_ZIP = 7;

    void pickZip() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        i.addCategory(Intent.CATEGORY_OPENABLE);
        i.setType("*/*");
        startActivityForResult(i, PICK_ZIP);
    }

    @Override
    protected void onActivityResult(int req, int result, Intent data) {
        super.onActivityResult(req, result, data);
        if (req == PICK_ZIP && result == RESULT_OK && data != null && data.getData() != null) {
            importZip(data.getData());
        }
    }

    /** Overwrites the app's tap files with the sjjm_H_NNN_marks.txt entries of the zip (other entries are ignored). */
    void importZip(Uri uri) {
        stopPlayer();
        int n = 0;
        try (java.io.InputStream in = getContentResolver().openInputStream(uri)) {
            n = TapZip.importInto(in, dir);
        } catch (Exception e) {
            Toast.makeText(this, "Import error: " + e.getMessage(), Toast.LENGTH_LONG).show();
            return;
        }
        if (current != null) {
            loadMarks(current);               // the open song may have been replaced
        }
        adapter.notifyDataSetChanged();
        say(n + " tap files imported (overwritten).");
        Toast.makeText(this, n + " tap files imported.", Toast.LENGTH_LONG).show();
    }

    // --- zip and share -------------------------------------------------------------------------------

    void shareZip() {
        File[] files = dir.listFiles((d, name) -> name.endsWith("_marks.txt"));
        if (files == null || files.length == 0) {
            Toast.makeText(this, "No tap files yet.", Toast.LENGTH_SHORT).show();
            return;
        }
        try {
            String name = "sjj_tap_files_" + LocalDateTime.now(java.time.ZoneId.systemDefault()).format(DateTimeFormatter.ofPattern("yyyyMMdd_HHmm", Locale.US)) + ".zip";
            ContentResolver cr = getContentResolver();
            ContentValues v = new ContentValues();
            v.put(MediaStore.Downloads.DISPLAY_NAME, name);
            v.put(MediaStore.Downloads.MIME_TYPE, "application/zip");
            v.put(MediaStore.Downloads.RELATIVE_PATH, "Download");
            Uri uri = cr.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
            if (uri == null) {
                throw new IOException("cannot create the file in the Downloads folder");
            }
            TapZip.write(cr.openOutputStream(uri), files);
            Intent send = new Intent(Intent.ACTION_SEND);
            send.setType("application/zip");
            send.putExtra(Intent.EXTRA_STREAM, uri);
            send.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            startActivity(Intent.createChooser(send, "Share tap files"));
            say(files.length + " tap files in Downloads/" + name + ".");
        } catch (Exception e) {
            Toast.makeText(this, "Zip error: " + e.getMessage(), Toast.LENGTH_LONG).show();
        }
    }
}
