package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;
import static org.robolectric.Shadows.shadowOf;

import android.widget.TextView;

import org.json.JSONObject;
import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;

/** Song list, language handling, the web page texts and the downloads (against a fake jw.org). */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class IndexTest {
    MainActivity a;

    @Before
    public void setUp() {
        Fixtures.installWeb();
        a = Fixtures.activity();
    }

    String status() {
        Fixtures.idle();
        return a.status.getText().toString();
    }

    void write(File f, String s) throws Exception {
        Files.write(f.toPath(), s.getBytes(StandardCharsets.UTF_8));
    }

    static SongIndex.Song song(int n, long size, String md5) {
        SongIndex.Song s = new SongIndex.Song();
        s.n = n;
        s.title = n + ". Song " + n;
        s.url = "https://cdn.test/" + s.stem() + ".mp3";
        s.size = size;
        s.md5 = md5;
        return s;
    }

    // --- start-up and the song list ---------------------------------------------------------------

    @Test
    public void startsWithAHintWhenThereIsNoList() {
        assertTrue(status().startsWith("Press Download"));
        assertTrue(a.songs.isEmpty());
        assertTrue(a.dir.isDirectory());
        assertEquals("H", a.lang);
    }

    @Test
    public void staticNames() {
        assertEquals("sjjm_H_007", song(7, 0, "").stem());
        assertEquals("Hungarian", a.langName("H"));
        assertEquals("English", a.langName("E"));
        assertEquals("German", a.langName("X"));
        assertTrue(a.indexFile("H").getName().equals("index.json"));
        assertTrue(a.indexFile("E").getName().equals("index_E.json"));
        assertEquals("sjjm_X_007_text.json", WebText.cacheFile(a.getFilesDir(), "X", 7).getName());
        assertEquals("sjjm_H_007.mp3", a.file(song(7, 0, "")).getName());
        assertEquals("sjjm_H_007_marks.txt", a.marksFile(song(7, 0, "")).getName());
    }

    @Test
    public void setIndexKeepsSongsOnlySortedAndNamed() throws Exception {
        String json = Fixtures.index("H",
                Fixtures.entry("H", 5, "5. Five", 50, "abc", null),
                Fixtures.entry("H", 2, "2. Two", 20, null, null),
                Fixtures.entry("H", 500, "500. Narration", 1, null, null),
                new JSONObject().put("title", "x").put("filesize", 1)
                        .put("file", new JSONObject().put("url", "https://cdn.test/other.mp4")));
        a.setIndex(json);
        assertEquals(2, a.songs.size());
        assertEquals(2, a.songs.get(0).n);
        assertEquals(5, a.songs.get(1).n);
        assertEquals("abc", a.songs.get(1).md5);
        assertEquals("", a.songs.get(0).md5);
        assertEquals(50, a.songs.get(1).size);
        assertEquals("2 songs in the list.", status());
    }

    @Test(expected = Exception.class)
    public void setIndexRejectsBrokenJson() throws Exception {
        a.setIndex("{\"files\": 3}");
    }

    @Test
    public void cachedIndexIsLoadedAtStart() throws Exception {
        write(new File(a.getFilesDir(), "index.json"), Fixtures.index("H", Fixtures.entry("H", 1, "1. One", 10, null, null)));
        a.loadCachedIndex();
        assertEquals(1, a.songs.size());
        assertEquals("1 songs in the list.", status());
    }

    @Test
    public void brokenCachedIndexIsReported() throws Exception {
        write(new File(a.getFilesDir(), "index.json"), "not json");
        a.loadCachedIndex();
        assertTrue(status().startsWith("Could not read the saved list"));
    }

    @Test
    public void titlesDropTheNumberPrefix() throws Exception {
        SongIndex.Song s = song(3, 1, "");
        assertEquals("Song 3", a.titleOf(s));
        a.titles.put(3, "3. Három");
        assertEquals("Három", a.titleOf(s));
        a.titles.put(3, "Plain");
        assertEquals("Plain", a.titleOf(s));
    }

    @Test
    public void listRowsShowMarksAndDownloadState() throws Exception {
        SongIndex.Song s1 = song(1, 3, ""), s2 = song(2, 3, "");
        a.songs.add(s1);
        a.songs.add(s2);
        Files.write(a.file(s1).toPath(), new byte[]{1, 2, 3});
        write(a.marksFile(s1), "x");
        TextView t1 = (TextView) a.adapter.getView(0, null, null);
        TextView t2 = (TextView) a.adapter.getView(1, null, null);
        assertEquals("✓  1. Song 1", t1.getText().toString());
        assertEquals("     2. Song 2  (not downloaded)", t2.getText().toString());
        assertEquals(android.graphics.Color.BLACK, t1.getCurrentTextColor());
        assertEquals(android.graphics.Color.GRAY, t2.getCurrentTextColor());
        // the converted view is reused
        assertTrue(a.adapter.getView(1, t1, null) == t1);
    }

    @Test
    public void clickingASongThatIsNotDownloadedOnlyToasts() {
        a.songs.add(song(4, 1, ""));
        a.select(a.songs.get(0));
        assertEquals("This song is not downloaded yet.", org.robolectric.shadows.ShadowToast.getTextOfLatestToast());
        assertNull(a.current);
    }

    // --- languages and markers ---------------------------------------------------------------------

    Object[][] markers() {
        return new Object[][]{{"00:00:20.500", 12L}, {"00:00:05.000", 11L}, {"00:00:30.000", null}};
    }

    @Test
    public void langIndexReadsTitlesAndSortedCues() throws Exception {
        write(a.indexFile("H"), Fixtures.index("H",
                Fixtures.entry("H", 1, "1. Egy", 10, null, markers()),
                Fixtures.entry("H", 2, "2. Kettő", 10, null, null),
                new JSONObject().put("title", "x").put("file", new JSONObject().put("url", "https://cdn.test/no.mp3"))));
        a.loadLangIndex();
        assertEquals("1. Egy", a.titles.get(1));
        assertEquals("2. Kettő", a.titles.get(2));
        assertNull(a.titles.get(3));
        List<SongIndex.Cue> c = a.cues.get(1);
        assertEquals(2, c.size());
        assertEquals(5.0, c.get(0).start, 1e-9);
        assertEquals(11L, c.get(0).pid);
        assertEquals(20.5, c.get(1).start, 1e-9);
        assertTrue(a.cues.get(2).isEmpty());
    }

    @Test
    public void langIndexWithoutAFileIsEmpty() {
        a.titles.put(9, "stale");
        a.cues.put(9, new java.util.ArrayList<>());
        a.loadLangIndex();
        assertEquals(0, a.titles.size());
        assertEquals(0, a.cues.size());
    }

    @Test
    public void brokenLangIndexIsReported() throws Exception {
        write(a.indexFile("H"), "{");
        a.loadLangIndex();
        assertTrue(status().startsWith("Could not read the Hungarian list"));
    }

    @Test
    public void switchingTheLanguageStoresItAndReadsItsList() throws Exception {
        write(a.indexFile("E"), Fixtures.index("E", Fixtures.entry("E", 1, "1. One", 10, null, markers())));
        a.setLang("E");
        assertEquals("E", a.lang);
        assertEquals("1. One", a.titles.get(1));
        assertEquals("E", a.getPreferences(android.content.Context.MODE_PRIVATE).getString("lang", "?"));
        assertFalse(status().startsWith("Press Download to fetch"));   // the list is there, the texts are fetched on demand
    }

    @Test
    public void switchingToALanguageWithoutAListHintsToDownload() {
        a.setLang("E");
        assertTrue(status().startsWith("Press Download to fetch the English"));
    }

    @Test
    public void switchingToTheSameLanguageDoesNothing() {
        a.titles.put(1, "kept");
        a.setLang("H");
        assertEquals("kept", a.titles.get(1));
    }

    @Test
    public void noHintWhenTheLanguageIsFullyDownloaded() throws Exception {
        write(a.indexFile("X"), Fixtures.index("X", Fixtures.entry("X", 1, "1. Eins", 10, null, null)));
        a.say("before");
        Fixtures.idle();
        a.setLang("X");
        assertEquals("before", status());
    }

    @Test
    public void savedLanguageIsRestoredAndUnknownOnesIgnored() {
        a.getPreferences(android.content.Context.MODE_PRIVATE).edit().putString("lang", "X").commit();
        MainActivity b = org.robolectric.Robolectric.buildActivity(MainActivity.class).create().get();
        assertEquals("X", b.lang);
        b.getPreferences(android.content.Context.MODE_PRIVATE).edit().putString("lang", "Q").commit();
        MainActivity c = org.robolectric.Robolectric.buildActivity(MainActivity.class).create().get();
        assertEquals("H", c.lang);
    }

    @Test
    public void languageSpinnerSwitchesTheLanguage() {
        a.langSpin.setSelection(1);
        shadowOf(android.os.Looper.getMainLooper()).idle();
        assertEquals("E", a.lang);
        a.langSpin.getOnItemSelectedListener().onNothingSelected(null);
    }

    // --- the web page texts ------------------------------------------------------------------------

    /** The cache file of a song with the given {pid -> text} lines (the format of WebText.write). */
    void textCache(String lg, int n, Map<Long, String> lines) throws Exception {
        WebText.write(a.getFilesDir(), lg, n, 1000 + n, "https://www.jw.org/test", lines);
    }

    @Test
    public void loadTextWithoutACacheOrDocidIsEmpty() {
        assertTrue(a.loadText(1, "H").isEmpty());
    }

    @Test
    public void loadTextReadsTheCachedParagraphs() throws Exception {
        textCache("H", 1, Map.of(8L, "Line one", 9L, "Line two"));
        textCache("H", 2, Map.of(3L, "Other"));
        Map<Long, String> m = a.loadText(1, "H");
        assertEquals(2, m.size());
        assertEquals("Line one", m.get(8L));
        assertEquals("Other", a.loadText(2, "H").get(3L));
    }

    @Test
    public void loadTextOfACorruptCacheIsEmpty() throws Exception {
        write(WebText.cacheFile(a.getFilesDir(), "H", 1), "this is not json");
        assertTrue(a.loadText(1, "H").isEmpty());
    }

    @Test
    public void loadTextFetchesAMissingPageOnceAndCachesIt() throws Exception {
        a.docids.put(5, 1234L);
        Fixtures.WEB.put(WebText.pageUrl("H", 1234), Fixtures.page(1234, "First line of the test song"));
        Map<Long, String> m = a.loadText(5, "H");
        assertEquals("First line of the test song", m.get(3L));
        assertTrue(WebText.cacheFile(a.getFilesDir(), "H", 5).exists());
        Fixtures.WEB.clear();                                       // the second time no request is made
        assertEquals("First line of the test song", a.loadText(5, "H").get(3L));
    }

    @Test
    public void loadTextOfAnotherLanguageNeverFetches() {
        a.docids.put(5, 1234L);
        Fixtures.WEB.put(WebText.pageUrl("E", 1234), Fixtures.page(1234, "x"));
        assertTrue(a.loadText(5, "E").isEmpty());
        assertFalse(WebText.cacheFile(a.getFilesDir(), "E", 5).exists());
    }

    @Test
    public void loadTextOfAFailingPageIsEmpty() {
        a.docids.put(5, 1234L);
        WebText.retryPauseMs = 0;
        assertTrue(a.loadText(5, "H").isEmpty());                    // no page on the fake server
        Fixtures.WEB.put(WebText.pageUrl("H", 1234), Fixtures.page(999, "x"));
        assertTrue(a.loadText(5, "H").isEmpty());                    // the page of another document
        assertFalse(WebText.cacheFile(a.getFilesDir(), "H", 5).exists());
    }

    @Test
    public void reloadTextWithoutASongDoesNothing() {
        a.reloadText();
        assertTrue(a.curText.isEmpty());
    }

    @Test
    public void reloadTextFillsTheLyricsOfTheOpenSong() throws Exception {
        textCache("H", 1, Map.of(11L, "First"));
        write(a.indexFile("H"), Fixtures.index("H", Fixtures.entry("H", 1, "1. Egy", 10, null, markers())));
        a.loadLangIndex();
        a.current = song(1, 1, "");
        a.shownCue = 5;
        a.reloadText();
        Fixtures.await(() -> !a.curText.isEmpty());
        assertEquals("First", a.curText.get(11L));
        assertEquals(2, a.curCues.size());
        assertEquals(-2, a.shownCue);
    }

    @Test
    public void reloadTextIgnoresAnAnswerForAnotherSongOrLanguage() throws Exception {
        textCache("H", 1, Map.of(11L, "First"));
        a.current = song(1, 1, "");
        a.reloadText();
        a.current = song(2, 1, "");               // changed while the thread was loading
        for (int i = 0; i < 50; i++) {
            Fixtures.idle();
            Thread.yield();
        }
        Fixtures.settle(300);
        assertTrue(a.curText.isEmpty());
        // a song without cues gets an empty list
        a.current = song(1, 1, "");
        a.reloadText();
        Fixtures.await(() -> !a.curText.isEmpty());
        assertTrue(a.curCues.isEmpty());
    }

    // --- network helpers -----------------------------------------------------------------------------

    @Test
    public void readAllAndMd5() throws Exception {
        byte[] body = new byte[100000];
        new java.util.Random(2).nextBytes(body);
        Fixtures.WEB.put("https://x.test/f", body);
        assertTrue(java.util.Arrays.equals(body, MainActivity.readAll(MainActivity.open("https://x.test/f"))));
        File f = File.createTempFile("md5", ".bin");
        try {
            Files.write(f.toPath(), "abc".getBytes(StandardCharsets.UTF_8));
            assertEquals("900150983cd24fb0d6963f7d28e17f72", MainActivity.md5(f));
        } finally {
            f.delete();
        }
    }

    @Test
    public void openFailsForAnUnknownUrl() throws Exception {
        try {
            MainActivity.readAll(MainActivity.open("https://x.test/none"));
            fail();
        } catch (java.io.IOException e) {
            assertTrue(e.getMessage().contains("404"));
        }
    }

    // --- text download -------------------------------------------------------------------------------

    static String md5(byte[] b) throws Exception {
        StringBuilder sb = new StringBuilder();
        for (byte x : java.security.MessageDigest.getInstance("MD5").digest(b)) {
            sb.append(String.format("%02x", x));
        }
        return sb.toString();
    }

    @Test
    public void downloadTextsFetchesOnlyTheMissingSongsUpTo164() throws Exception {
        WebText.pauseMs = 0;
        WebText.retryPauseMs = 0;
        writeIndexWithDocids(1, 2, 165);                             // 165 is not a songbook song: skipped
        textCache("H", 1, Map.of(3L, "cached"));
        Fixtures.serveEpub("H", Fixtures.epub("1002.xhtml", Fixtures.xhtml(1002, "Second song"),
                "1165.xhtml", Fixtures.xhtml(1165, "Never asked")));
        assertNull(a.tryDownloadTexts("H"));
        assertEquals("cached", WebText.load(a.getFilesDir(), "H", 1).get(3L));
        assertEquals("Second song", WebText.load(a.getFilesDir(), "H", 2).get(3L));
        assertNull(WebText.load(a.getFilesDir(), "H", 165));
        assertTrue(WebText.validEpub(WebText.epubFile(a.getFilesDir(), "H")));
        assertTrue(status().contains("Downloading the Hungarian songbook EPUB"));
    }

    @Test
    public void downloadTextsReadsASongMissingFromTheEpubFromItsPage() throws Exception {
        WebText.pauseMs = 0;
        WebText.retryPauseMs = 0;
        writeIndexWithDocids(1, 2, 3);
        Fixtures.serveEpub("H", Fixtures.epub("1001.xhtml", Fixtures.xhtml(1001, "From the epub")));
        Fixtures.WEB.put(WebText.pageUrl("H", 1002), Fixtures.page(1002, "From a page"));
        Fixtures.WEB.put(WebText.pageUrl("H", 1003), Fixtures.page(1003, "Another page"));
        assertNull(a.tryDownloadTexts("H"));
        assertEquals("From the epub", WebText.load(a.getFilesDir(), "H", 1).get(3L));
        assertEquals("From a page", WebText.load(a.getFilesDir(), "H", 2).get(3L));
        assertEquals("Another page", WebText.load(a.getFilesDir(), "H", 3).get(3L));
        assertTrue(status().contains("Downloading the Hungarian texts: song 3"));
    }

    @Test
    public void downloadTextsReportsTheFailuresAndGoesOn() throws Exception {
        WebText.pauseMs = 0;
        WebText.retryPauseMs = 0;
        writeIndexWithDocids(1, 2, 3);
        Fixtures.serveEpub("H", Fixtures.epub("1002.xhtml", Fixtures.xhtml(1002, "Second song"),
                "1003.xhtml", Fixtures.xhtml(999, "Wrong document")));
        String err = a.tryDownloadTexts("H");                        // song 1: no member, no page; song 3: wrong doc
        assertTrue(err, err.startsWith("2 of 3 texts failed: "));
        assertNotNull(WebText.load(a.getFilesDir(), "H", 2));
    }

    @Test
    public void downloadTextsWithoutAnEpubLinkReportsIt() throws Exception {
        writeIndexWithDocids(1);
        String err = a.tryDownloadTexts("H");                        // the media API is not on the fake server
        assertTrue(err, err.startsWith("no EPUB: "));
        assertFalse(WebText.epubFile(a.getFilesDir(), "H").exists());
    }

    @Test
    public void downloadTextsWithoutAListReportsIt() throws Exception {
        assertTrue(a.tryDownloadTexts("H").startsWith("no list: "));
    }

    /** Writes the index of language H with the songs `ns`; song n has the docid 1000 + n. */
    void writeIndexWithDocids(int... ns) throws Exception {
        JSONObject[] es = new JSONObject[ns.length];
        for (int i = 0; i < ns.length; i++) {
            es[i] = Fixtures.entry("H", ns[i], ns[i] + ". Song", 10, null, null).put("docid", 1000 + ns[i]);
        }
        write(a.indexFile("H"), Fixtures.index("H", es));
    }

    // --- the whole download --------------------------------------------------------------------------

    byte[] bytes(int n) {
        byte[] b = new byte[n];
        for (int i = 0; i < n; i++) {
            b[i] = (byte) (i * 7);
        }
        return b;
    }

    void waitForDownload() {
        Fixtures.await(() -> !a.downloading && a.downloadBtn.isEnabled());
    }

    @Test
    public void downloadFetchesTheListTheTextsAndTheMissingRecordings() throws Exception {
        byte[] s1 = bytes(100), s2 = bytes(200), s3 = bytes(300);
        String list = Fixtures.index("H",
                Fixtures.entry("H", 1, "1. One", 100, md5(s1), null).put("docid", 1001),
                Fixtures.entry("H", 2, "2. Two", 200, null, null),
                Fixtures.entry("H", 3, "3. Three", 300, md5(s3), null),
                Fixtures.entry("H", 4, "4. Four", 400, null, null));
        Fixtures.WEB.put(MainActivity.API, list.getBytes(StandardCharsets.UTF_8));
        Fixtures.WEB.put("https://cdn.test/sjjm_H_001.mp3", s1);
        Fixtures.WEB.put("https://cdn.test/sjjm_H_002.mp3", s2);
        byte[] bad = bytes(300);
        bad[299] ^= 1;
        Fixtures.WEB.put("https://cdn.test/sjjm_H_003.mp3", bad);                 // same size, wrong checksum
        Fixtures.WEB.put("https://cdn.test/sjjm_H_004.mp3", bytes(10));           // wrong size
        Fixtures.serveEpub("H", Fixtures.epub("1001.xhtml", Fixtures.xhtml(1001, "First line of the test song")));
        Files.write(new File(a.dir, "sjjm_H_002.mp3").toPath(), s2);                // already there
        a.downloadBtn.performClick();
        assertFalse(a.downloadBtn.isEnabled());
        assertFalse(a.langSpin.isEnabled());
        a.startDownload();                                                      // a second press is ignored
        waitForDownload();
        assertEquals(4, a.songs.size());
        assertTrue(a.file(a.songs.get(0)).exists());
        assertFalse(a.file(a.songs.get(2)).exists());
        assertFalse(a.file(a.songs.get(3)).exists());
        assertFalse(new File(a.dir, "sjjm_H_003.part").exists());
        assertEquals("Done: 2 songs downloaded, failed: 2.", status());
        assertTrue(a.langSpin.isEnabled());
        assertEquals("First line of the test song", WebText.load(a.getFilesDir(), "H", 1).get(3L));
        assertTrue(new File(a.getFilesDir(), "index.json").exists());
    }

    @Test
    public void downloadOfAnotherLanguageAlsoFetchesItsList() throws Exception {
        a.lang = "E";
        Fixtures.WEB.put(MainActivity.API, Fixtures.index("H", Fixtures.entry("H", 1, "1. Egy", 3, null, null))
                .getBytes(StandardCharsets.UTF_8));
        Fixtures.WEB.put("https://cdn.test/sjjm_H_001.mp3", new byte[]{1, 2, 3});
        Fixtures.WEB.put(String.format(java.util.Locale.US, MainActivity.SONGS_API, "E"),
                Fixtures.index("E", Fixtures.entry("E", 1, "1. One", 3, null, markers())).getBytes(StandardCharsets.UTF_8));
        a.startDownload();
        waitForDownload();
        assertEquals("One", a.titleOf(a.songs.get(0)));
        assertTrue(a.indexFile("E").exists());
        assertEquals("Done: 1 songs downloaded.", status());      // no docid in the list: nothing to fetch
    }

    @Test
    public void downloadReportsAMissingList() {
        a.startDownload();
        waitForDownload();
        assertTrue(status().startsWith("Download error: "));
    }

    @Test
    public void downloadReportsAnInvalidList() {
        Fixtures.WEB.put(MainActivity.API, "{\"nothing\":1}".getBytes(StandardCharsets.UTF_8));
        a.startDownload();
        waitForDownload();
        assertTrue(status().startsWith("Invalid list"));                          // nothing is downloaded after it
        assertFalse(status().startsWith("Done"));
    }

    @Test
    public void aSecondPressWhileDownloadingStartsNoSecondDownload() throws Exception {
        Fixtures.WEB.put(MainActivity.API, Fixtures.index("H", Fixtures.entry("H", 1, "1. One", 3, null, null))
                .getBytes(StandardCharsets.UTF_8));
        Fixtures.WEB.put("https://cdn.test/sjjm_H_001.mp3", new byte[]{1, 2, 3});
        a.startDownload();
        a.startDownload();
        a.startDownload();
        waitForDownload();
        Fixtures.idle();
        int lists = 0;
        synchronized (Fixtures.REQUESTS) {
            for (String u : Fixtures.REQUESTS) {
                lists += u.equals(MainActivity.API) ? 1 : 0;
            }
        }
        assertEquals(1, lists);
    }

    // --- mutation step 197: MainActivity text loading, download progress and connections ---------------

    List<String> recordStatus() {
        List<String> seen = new ArrayList<>();
        a.status.addTextChangedListener(new android.text.TextWatcher() {
            @Override
            public void beforeTextChanged(CharSequence s, int st, int c, int af) {
                // Intentionally empty: only text changes are recorded.
            }

            @Override
            public void onTextChanged(CharSequence s, int st, int b, int c) {
                seen.add(s.toString());
            }

            @Override
            public void afterTextChanged(android.text.Editable s) {
                // Intentionally empty: only text changes are recorded.
            }
        });
        return seen;
    }

    @Test
    public void loadTextAlwaysReturnsAMapTheCallerMayChange() throws Exception {
        a.loadText(1, "H").put(1L, "x");                           // no cache
        write(WebText.cacheFile(a.getFilesDir(), "H", 1), "this is not json");
        a.loadText(1, "H").put(1L, "x");                           // corrupt cache
        textCache("H", 2, Map.of(8L, "x"));
        a.loadText(2, "H").put(1L, "x");                           // cached
    }

    @Test
    public void openSetsTheUserAgentAndTheTimeouts() throws Exception {
        java.net.HttpURLConnection c = MainActivity.open("https://cdn.test/x");
        assertEquals("Mozilla/5.0 (personal use; sjj-rocksmith)", c.getRequestProperty("User-Agent"));
        assertEquals(30000, c.getConnectTimeout());
        assertEquals(60000, c.getReadTimeout());
    }

    @Test
    public void downloadReportsEachRecordingWithItsPositionInTheQueue() throws Exception {
        List<String> seen = recordStatus();
        Fixtures.WEB.put(MainActivity.API, Fixtures.index("H",
                Fixtures.entry("H", 1, "1. A", 10, null, null),
                Fixtures.entry("H", 2, "2. B", 20, null, null),
                Fixtures.entry("H", 3, "3. C", 0, null, null),
                Fixtures.entry("H", 4, "4. D", 40, null, null),
                Fixtures.entry("H", 5, "5. E", 50, null, null)).getBytes(StandardCharsets.UTF_8));
        Files.write(new File(a.dir, "sjjm_H_001.mp3").toPath(), bytes(10));     // complete: not fetched again
        Files.write(new File(a.dir, "sjjm_H_002.mp3").toPath(), bytes(5));      // wrong size: fetched again
        Fixtures.WEB.put("https://cdn.test/sjjm_H_002.mp3", bytes(20));
        Fixtures.WEB.put("https://cdn.test/sjjm_H_003.mp3", new byte[0]);       // empty and missing: still fetched
        Fixtures.WEB.put("https://cdn.test/sjjm_H_004.mp3", bytes(7));          // wrong size: fails
        Fixtures.WEB.put("https://cdn.test/sjjm_H_005.mp3", bytes(50));
        a.startDownload();
        waitForDownload();
        Fixtures.idle();
        assertTrue(seen.toString(), seen.contains("Fetching the list..."));
        assertFalse(seen.toString(), seen.contains("Fetching the English list..."));
        assertFalse(seen.toString(), seen.contains("Downloading: song 1 (1/5)"));
        assertTrue(seen.toString(), seen.contains("Downloading: song 2 (2/5)"));
        assertTrue(seen.toString(), seen.contains("Downloading: song 3 (3/5)"));
        assertTrue(seen.toString(), seen.contains("Downloading: song 4 (4/5)"));
        assertTrue(seen.toString(), seen.contains("Downloading: song 5 (5/5)"));
        assertTrue(a.file(a.songs.get(2)).exists());
        assertTrue(status(), status().startsWith("Done: 4 songs downloaded, failed: 1"));
    }

    @Test
    public void downloadOfAnotherLanguageAnnouncesItsListAndRefreshesTheSongList() throws Exception {
        Fixtures.WEB.put(MainActivity.API, Fixtures.index("H", Fixtures.entry("H", 1, "1. Egy", 3, null, null))
                .getBytes(StandardCharsets.UTF_8));
        Files.write(new File(a.dir, "sjjm_H_001.mp3").toPath(), new byte[]{1, 2, 3});
        int[] n = {0};
        a.adapter.registerDataSetObserver(new android.database.DataSetObserver() {
            @Override
            public void onChanged() {
                n[0]++;
            }
        });
        a.startDownload();
        waitForDownload();
        int same = n[0];
        a.lang = "E";
        Fixtures.WEB.put(String.format(java.util.Locale.US, MainActivity.SONGS_API, "E"),
                Fixtures.index("E", Fixtures.entry("E", 1, "1. One", 3, null, markers())).getBytes(StandardCharsets.UTF_8));
        List<String> seen = recordStatus();
        n[0] = 0;
        a.startDownload();
        waitForDownload();
        Fixtures.idle();
        assertTrue(seen.toString(), seen.contains("Fetching the English list..."));
        assertEquals(same + 1, n[0]);                              // the extra refresh after the other list was read
    }

    @Test
    public void aFailedDownloadStillRefreshesTheListOnce() {
        int[] n = {0};
        a.adapter.registerDataSetObserver(new android.database.DataSetObserver() {
            @Override
            public void onChanged() {
                n[0]++;
            }
        });
        a.startDownload();
        waitForDownload();
        Fixtures.idle();
        assertEquals(1, n[0]);
    }

    @Test
    public void anInvalidListIsReportedWithItsReason() {
        List<String> seen = recordStatus();
        Fixtures.WEB.put(MainActivity.API, "{\"nothing\":1}".getBytes(StandardCharsets.UTF_8));
        a.startDownload();
        waitForDownload();
        Fixtures.idle();
        boolean found = false;
        for (String t : seen) {
            found |= t.startsWith("Invalid list: ") && t.length() > "Invalid list: ".length();
        }
        assertTrue(seen.toString(), found);
    }

    // --- mutation step 21 ---------------------------------------------------------------------------

    @Test
    public void setIndexReplacesTheWholeList() throws Exception {
        a.setIndex(Fixtures.index("H", Fixtures.entry("H", 1, "1. A", 1, null, null),
                Fixtures.entry("H", 2, "2. B", 1, null, null)));
        a.setIndex(Fixtures.index("H", Fixtures.entry("H", 3, "3. C", 1, null, null)));
        assertEquals(1, a.songs.size());
        assertEquals(3, a.songs.get(0).n);
    }

    @Test
    public void loadLangIndexForgetsTheDocidsOfThePreviousList() {
        a.docids.put(5, 1234L);
        a.loadLangIndex();                                              // no list file: everything is forgotten
        assertEquals(0, a.docids.size());
    }

    @Test
    public void downloadNamesTheTextErrorInItsSummary() throws Exception {
        Fixtures.WEB.put(MainActivity.API, Fixtures.index("H",
                Fixtures.entry("H", 1, "1. One", 3, null, null).put("docid", 1001)).getBytes(StandardCharsets.UTF_8));
        Fixtures.WEB.put("https://cdn.test/sjjm_H_001.mp3", new byte[]{1, 2, 3});   // no EPUB is served
        a.startDownload();
        waitForDownload();
        assertTrue(status(), status().startsWith("Done: 1 songs downloaded; texts: no EPUB: "));
    }

    static Thread textPauseThread() {
        for (Map.Entry<Thread, StackTraceElement[]> e : Thread.getAllStackTraces().entrySet()) {
            boolean sleeping = false;
            for (StackTraceElement f : e.getValue()) {
                sleeping |= f.getMethodName().equals("downloadAll") && e.getKey().getState() == Thread.State.TIMED_WAITING;
            }
            if (sleeping) {
                return e.getKey();
            }
        }
        return null;
    }

    @Test
    public void anInterruptedDownloadSaysSoAndKeepsTheInterruptFlag() throws Exception {
        long pause = WebText.pauseMs, retry = WebText.retryPauseMs;
        WebText.pauseMs = 20000;                                        // the pause between two page requests
        WebText.retryPauseMs = 0;
        try {
            Fixtures.WEB.put(MainActivity.API, Fixtures.index("H",
                    Fixtures.entry("H", 1, "1. One", 3, null, null).put("docid", 1001),
                    Fixtures.entry("H", 2, "2. Two", 3, null, null).put("docid", 1002)).getBytes(StandardCharsets.UTF_8));
            Fixtures.serveEpub("H", Fixtures.epub("9.xhtml", Fixtures.xhtml(9, "Another song")));
            a.startDownload();
            Thread[] t = {null};
            Fixtures.await(() -> (t[0] = textPauseThread()) != null);
            t[0].interrupt();
            t[0].join(20000);
            waitForDownload();
            assertEquals("Download interrupted.", status());
            assertTrue(t[0].isInterrupted());
        } finally {
            WebText.pauseMs = pause;
            WebText.retryPauseMs = retry;
        }
    }

    @Test
    public void initialListIsNotNull() {
        assertNotNull(a.songs);
    }
}
