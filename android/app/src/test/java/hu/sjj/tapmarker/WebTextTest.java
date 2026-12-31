package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.json.JSONArray;
import org.json.JSONObject;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/** The web page parser and cache (WebText), against invented pages; the parser passes the vectors shared with Python. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class WebTextTest {
    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    @Before
    public void setUp() {
        Fixtures.installWeb();
        WebText.pauseMs = 0;
        WebText.retryPauseMs = 0;
    }

    /** tests/web_text_vectors.json of the repository (the unit tests run in android/app). */
    static JSONObject vectors() throws Exception {
        File f = new File("../../tests/web_text_vectors.json");
        if (!f.exists()) {
            f = new File("tests/web_text_vectors.json");
        }
        return new JSONObject(new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8));
    }

    @Test
    public void parsePassesTheSharedVectors() throws Exception {
        JSONArray vs = vectors().getJSONArray("vectors");
        assertTrue(vs.length() >= 2);
        for (int i = 0; i < vs.length(); i++) {
            JSONObject v = vs.getJSONObject(i);
            Map<Long, String> expected = new LinkedHashMap<>();
            JSONObject e = v.getJSONObject("expected");
            for (Iterator<String> it = e.keys(); it.hasNext();) {
                String k = it.next();
                expected.put(Long.parseLong(k), e.getString(k));
            }
            Map<Long, String> got = WebText.parseXhtml(v.getString("html"), v.getLong("docid"), "H", 1);
            assertEquals(v.getString("name"), expected, got);
            assertEquals(v.getString("name"), new ArrayList<>(expected.keySet()), new ArrayList<>(got.keySet()));
        }
    }

    @Test
    public void pageUrlAndCacheName() {
        assertEquals("https://www.jw.org/finder?wtlocale=E&docid=1102", WebText.pageUrl("E", 1102));
        assertEquals("sjjm_E_024_text.json", WebText.cacheFile(new File("d"), "E", 24).getName());
    }

    private void failsWith(String html, long docid, String... parts) {
        try {
            WebText.parse(html, docid, "X", 24, null);
            fail();
        } catch (WebText.WebTextError e) {
            for (String p : parts) {
                assertTrue(e.getMessage(), e.getMessage().contains(p));
            }
        }
    }

    @Test
    public void parseFailsLoudlyAndNamesSongLanguageAndUrl() {
        String where = "song 24, language X, " + WebText.pageUrl("X", 7);
        failsWith("<p>no pid</p>", 7, "no data-pid", where);
        failsWith("<body data-docid=\"8\"><p data-pid=\"3\">x</p></body>", 7, "document [8], not 7", where);
        failsWith("<p data-pid=\"3\">x</p>", 7, "document ?, not 7");
        failsWith("<body data-docid=\"7\"><div data-docid=\"8\"><p data-pid=\"3\">x</p></div></body>", 7, "not 7");
        failsWith("<body data-docid=\"7\"><h1 data-pid=\"2\">Title</h1><p data-pid=\"3\"> &nbsp; </p></body>", 7,
                "no paragraph text left", where);
    }

    private void xhtmlFailsWith(String xhtml, long docid, String... parts) {
        try {
            WebText.parseXhtml(xhtml, docid, "X", 24);
            fail();
        } catch (WebText.WebTextError e) {
            for (String p : parts) {
                assertTrue(e.getMessage(), e.getMessage().contains(p));
            }
        }
    }

    @Test
    public void parseXhtmlFailsLoudly() {
        xhtmlFailsWith("<body><p data-pid=\"3\">x</p></body>", 7, "document is ?, not 7", "song 24, language X");
        xhtmlFailsWith("<body class=\"docId-8\"><p data-pid=\"3\">x</p></body>", 7, "document is [8], not 7");
        xhtmlFailsWith("<body class=\"docId-7\"><h1 data-pid=\"2\">T</h1><p data-pid=\"3\"> &nbsp; </p></body>", 7,
                "no paragraph text left", "OEBPS/7.xhtml");
    }

    @Test
    public void epubUrlComesFromTheMediaAnswer() throws Exception {
        assertEquals("https://x.test/a.epub", WebText.epubUrl(
                "{\"files\":{\"H\":{\"EPUB\":[{\"file\":{\"url\":\"https://x.test/a.epub\"}}]}}}", "H"));
        try {
            WebText.epubUrl("{\"files\":{}}", "H");
            fail();
        } catch (WebText.WebTextError e) {
            assertTrue(e.getMessage().contains("language H"));
        }
    }

    @Test
    public void validEpubNeedsAZipWithTheOpf() throws Exception {
        File f = new File(tmp.getRoot(), "a.epub");
        assertFalse(WebText.validEpub(f));
        Files.write(f.toPath(), "not a zip".getBytes(StandardCharsets.UTF_8));
        assertFalse(WebText.validEpub(f));
        Files.write(f.toPath(), Fixtures.epub());
        assertTrue(WebText.validEpub(f));
    }

    @Test
    public void ensureEpubDownloadsOnceAndReplacesAnInvalidFile() throws Exception {
        File f = WebText.epubFile(tmp.getRoot(), "H");
        Files.write(f.toPath(), "broken".getBytes(StandardCharsets.UTF_8));
        Fixtures.serveEpub("H", Fixtures.epub("5.xhtml", Fixtures.xhtml(5, "x")));
        assertEquals(f, WebText.ensureEpub(tmp.getRoot(), "H"));
        assertTrue(WebText.validEpub(f));
        assertFalse(new File(f.getPath() + ".part").exists());
        Fixtures.WEB.clear();                                         // valid now: nothing is requested
        assertEquals(f, WebText.ensureEpub(tmp.getRoot(), "H"));
    }

    @Test
    public void ensureEpubRefusesAnInvalidDownload() throws Exception {
        Fixtures.serveEpub("H", "not a zip".getBytes(StandardCharsets.UTF_8));
        try {
            WebText.ensureEpub(tmp.getRoot(), "H");
            fail();
        } catch (java.io.IOException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("not valid"));
        }
        assertFalse(WebText.epubFile(tmp.getRoot(), "H").exists());
        assertFalse(new File(WebText.epubFile(tmp.getRoot(), "H").getPath() + ".part").exists());
    }

    @Test
    public void pageOnlySongIsReadFromThePageEvenWhenTheEpubHasIt() throws Exception {
        assertTrue(WebText.pageOnly("H", 35));
        assertFalse(WebText.pageOnly("H", 34));
        assertFalse(WebText.pageOnly("E", 35));
        Files.write(WebText.epubFile(tmp.getRoot(), "H").toPath(),
                Fixtures.epub("77.xhtml", Fixtures.xhtml(77, "from epub")));
        Fixtures.WEB.put(WebText.pageUrl("H", 77), Fixtures.page(77, "from page"));
        WebText.write(tmp.getRoot(), "H", 35, 77, "epub:sjj_H.epub", java.util.Collections.singletonMap(3L, "old epub"));
        assertTrue(WebText.needsFetch(tmp.getRoot(), "H", 35));          // an EPUB cache is stale for a page-only song
        assertEquals("from page", WebText.loadOrFetch(tmp.getRoot(), "H", 35, 77).get(3L));
        assertFalse(WebText.needsFetch(tmp.getRoot(), "H", 35));         // now cached from the page
        assertFalse(WebText.cachedSource(tmp.getRoot(), "H", 35).endsWith(".epub"));
        assertEquals("", WebText.cachedSource(tmp.getRoot(), "H", 36));
        assertTrue(WebText.needsFetch(tmp.getRoot(), "H", 36));
    }

    @Test
    public void loadOrFetchUsesTheEpubOnDiskBeforeThePage() throws Exception {
        Files.write(WebText.epubFile(tmp.getRoot(), "H").toPath(),
                Fixtures.epub("77.xhtml", Fixtures.xhtml(77, "from epub")));
        Fixtures.WEB.put(WebText.pageUrl("H", 78), Fixtures.page(78, "from page"));
        assertEquals("from epub", WebText.loadOrFetch(tmp.getRoot(), "H", 25, 77).get(3L));
        assertEquals("from page", WebText.loadOrFetch(tmp.getRoot(), "H", 26, 78).get(3L));   // no member: the page
        assertTrue(WebText.cacheFile(tmp.getRoot(), "H", 25).exists());
    }

    @Test
    public void parseNamesTheGivenUrl() {
        try {
            WebText.parse("x", 7, "H", 1, "https://final.test/x");
            fail();
        } catch (WebText.WebTextError e) {
            assertTrue(e.getMessage().contains("https://final.test/x"));
        }
    }

    @Test
    public void unescapeKnowsNumericNamedAndLeavesUnknown() {
        assertEquals("a & b < c > d \" e ' f", WebText.unescape("a &amp; b &lt; c &gt; d &quot; e &apos; f"));
        assertEquals("ééé ÿ", WebText.unescape("&eacute;&#233;&#xE9;&nbsp;&yuml;"));
        assertEquals("őű–…€", WebText.unescape("&odblac;&udblac;&ndash;&hellip;&euro;"));
        assertEquals("&nosuch; &#xZZ; &#99999999;", WebText.unescape("&nosuch; &#xZZ; &#99999999;"));
        assertEquals("a & b", WebText.unescape("a & b"));
    }

    @Test
    public void writeAndLoadRoundTripInPrintOrder() throws Exception {
        File dir = tmp.getRoot();
        Map<Long, String> lines = new LinkedHashMap<>();
        lines.put(9L, "Nine é");
        lines.put(5L, "Five");
        WebText.write(dir, "H", 24, 1102, "https://final.test/x", lines);
        assertFalse(new File(dir, "sjjm_H_024_text.json.part").exists());
        JSONObject doc = new JSONObject(new String(Files.readAllBytes(WebText.cacheFile(dir, "H", 24).toPath()),
                StandardCharsets.UTF_8));
        assertEquals("H", doc.getString("lang"));
        assertEquals(24, doc.getInt("song"));
        assertEquals(1102, doc.getLong("docid"));
        assertEquals("https://final.test/x", doc.getString("source"));
        assertTrue(doc.getString("fetched").matches("\\d{4}-\\d{2}-\\d{2}"));
        Map<Long, String> back = WebText.load(dir, "H", 24);
        assertEquals(lines, back);
    }

    private void putCache(String lang, int n, String content) throws Exception {
        Files.write(WebText.cacheFile(tmp.getRoot(), lang, n).toPath(), content.getBytes(StandardCharsets.UTF_8));
    }

    @Test
    public void loadIsNullForMissingCorruptOrIncompleteFiles() throws Exception {
        File dir = tmp.getRoot();
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "not json");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"lang\": \"H\"}");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"paragraphs\": {}}");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"paragraphs\": {\"3\": \"\"}}");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"paragraphs\": {\"3\": 5}}");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"paragraphs\": {\"x\": \"a\"}}");
        assertNull(WebText.load(dir, "H", 1));
        putCache("H", 1, "{\"paragraphs\": {\"3\": \"a\"}}");
        assertEquals("a", WebText.load(dir, "H", 1).get(3L));
    }

    @Test
    public void fetchParsesCachesAndSendsTheUserAgent() throws Exception {
        Fixtures.WEB.put(WebText.pageUrl("H", 1102), Fixtures.page(1102, "First line of the test song", "Second line"));
        Map<Long, String> m = WebText.fetch(tmp.getRoot(), "H", 24, 1102);
        assertEquals(2, m.size());
        assertEquals("Second line", m.get(4L));
        assertEquals(m, WebText.load(tmp.getRoot(), "H", 24));
        JSONObject doc = new JSONObject(new String(Files.readAllBytes(WebText.cacheFile(tmp.getRoot(), "H", 24).toPath()),
                StandardCharsets.UTF_8));
        assertEquals(WebText.pageUrl("H", 1102), doc.getString("source"));
    }

    @Test
    public void fetchRetriesTwiceThenFailsAndWritesNothing() throws Exception {
        List<Integer> attempts = new ArrayList<>();
        try {
            WebText.fetch(tmp.getRoot(), "H", 24, 1102);                // not on the fake server: IOException
            fail();
        } catch (java.io.IOException e) {
            attempts.add(1);
            assertTrue(e.getMessage(), e.getMessage().contains("404"));
        }
        assertEquals(1, attempts.size());
        assertEquals(1 + WebText.RETRIES, Fixtures.REQUESTS.size());   // the first attempt and exactly two retries
        assertFalse(WebText.cacheFile(tmp.getRoot(), "H", 24).exists());
    }

    @Test
    public void fetchPausesLongerBeforeEachRetry() throws Exception {
        WebText.retryPauseMs = 40;                                     // 40 ms, then 80 ms
        long t0 = System.nanoTime();
        try {
            WebText.fetch(tmp.getRoot(), "H", 24, 1102);
            fail();
        } catch (java.io.IOException e) {
            assertTrue(e.getMessage(), e.getMessage().contains("404"));
        }
        assertTrue((System.nanoTime() - t0) / 1_000_000 >= 120);
    }

    @Test
    public void unescapeKnowsTheHungarianAndTypographicNames() {
        assertEquals("ŐŰ—‘’‚“”„",
                WebText.unescape("&Odblac;&Udblac;&mdash;&lsquo;&rsquo;&sbquo;&ldquo;&rdquo;&bdquo;"));
        assertEquals("é", WebText.unescape("&#XE9;"));
    }

    @Test
    public void unescapeKeepsCodePointsOutOfRange() {
        assertEquals("\u0000|" + new String(Character.toChars(0x10FFFF)),
                WebText.unescape("&#0;|&#x10FFFF;"));
        assertEquals("&#x110000; &#99999999999; &#xFFFFFFFFFF;",
                WebText.unescape("&#x110000; &#99999999999; &#xFFFFFFFFFF;"));  // too large, or not even an int
    }

    @Test
    public void parseXhtmlDropsTheTitleParagraphAndParagraphsWithoutPid() throws Exception {
        Map<Long, String> m = WebText.parseXhtml("<body class=\"docId-7\"><p data-pid=\"2\">Title</p><p>no pid</p>"
                + "<p data-pid=\"3\">Line</p></body>", 7, "H", 1);
        assertEquals(Map.of(3L, "Line"), m);
    }

    @Test
    public void parseXhtmlRefusesTwoDocuments() {
        xhtmlFailsWith("<body class=\"docId-7\"><p data-pid=\"3\">x</p></body><body class=\"docId-8\"></body>", 7,
                "document is [7, 8], not 7");
    }

    @Test
    public void onlyAPageOnlySongNeedsRefetchingAnEpubCache() throws Exception {
        WebText.write(tmp.getRoot(), "H", 36, 77, "epub:sjj_H.epub", Map.of(3L, "epub line"));
        assertFalse(WebText.needsFetch(tmp.getRoot(), "H", 36));
    }

    @Test
    public void validEpubNeedsTheOpfAndAFile() throws Exception {
        File f = new File(tmp.getRoot(), "b.epub");
        try (java.util.zip.ZipOutputStream z = new java.util.zip.ZipOutputStream(Files.newOutputStream(f.toPath()))) {
            z.putNextEntry(new java.util.zip.ZipEntry("OEBPS/1.xhtml"));
            z.closeEntry();
        }
        assertFalse(WebText.validEpub(f));
        assertFalse(WebText.validEpub(tmp.getRoot()));                 // a directory
    }

    private static android.util.SparseArray<Long> ids(long... songAndDocid) {
        android.util.SparseArray<Long> a = new android.util.SparseArray<>();
        for (int i = 0; i < songAndDocid.length; i += 2) {
            a.put((int) songAndDocid[i], songAndDocid[i + 1]);
        }
        return a;
    }

    @Test
    public void downloadAllDoesNothingWhenNoSongUpTo164IsMissing() throws Exception {
        WebText.write(tmp.getRoot(), "H", 24, 77, "s", Map.of(3L, "cached"));
        List<String> said = new ArrayList<>();
        assertNull(WebText.downloadAll(tmp.getRoot(), "H", "Hungarian", ids(24, 77, 165, 78), said::add));
        assertTrue(said.isEmpty());
        assertTrue(Fixtures.REQUESTS.isEmpty());
        assertFalse(WebText.cacheFile(tmp.getRoot(), "H", 165).exists());
    }

    @Test
    public void downloadAllTakesSong164FromTheEpub() throws Exception {
        Fixtures.serveEpub("H", Fixtures.epub("77.xhtml", Fixtures.xhtml(77, "last song")));
        assertNull(WebText.downloadAll(tmp.getRoot(), "H", "Hungarian", ids(164, 77), s -> { }));
        assertEquals("last song", WebText.load(tmp.getRoot(), "H", 164).get(3L));
    }

    @Test
    public void downloadAllPausesOnlyBetweenTwoPages() throws Exception {
        WebText.pauseMs = 400;
        Fixtures.serveEpub("H", Fixtures.epub());
        Fixtures.WEB.put(WebText.pageUrl("H", 77), Fixtures.page(77, "a"));
        Fixtures.WEB.put(WebText.pageUrl("H", 78), Fixtures.page(78, "b"));
        List<Long> times = new ArrayList<>();
        List<String> said = new ArrayList<>();
        assertNull(WebText.downloadAll(tmp.getRoot(), "H", "Hungarian", ids(24, 77, 25, 78), s -> {
            times.add(System.nanoTime() / 1_000_000);
            said.add(s);
        }));
        assertEquals(List.of("Downloading the Hungarian songbook EPUB...", "Downloading the Hungarian texts: song 24",
                "Downloading the Hungarian texts: song 25"), said);
        assertTrue(times.get(1) - times.get(0) < 400);                 // no pause before the first page
        assertTrue(times.get(2) - times.get(1) >= 400);                // one before the second
        assertEquals("b", WebText.load(tmp.getRoot(), "H", 25).get(3L));
    }

    @Test
    public void downloadAllCountsFailuresAndNamesTheFirst() throws Exception {
        Fixtures.serveEpub("H", Fixtures.epub());
        String res = WebText.downloadAll(tmp.getRoot(), "H", "Hungarian", ids(24, 77, 25, 78), s -> { });
        assertTrue(res, res.startsWith("2 of 2 texts failed: 404 " + WebText.pageUrl("H", 77)));
    }

    @Test
    public void downloadAllReportsAMissingEpub() throws Exception {
        String res = WebText.downloadAll(tmp.getRoot(), "H", "Hungarian", ids(24, 77), s -> { });
        assertTrue(res, res.startsWith("no EPUB: 404 "));
    }

    @Test
    public void loadOrFetchKeepsAUsableCacheAndNeverFetchesWithoutAPositiveDocid() throws Exception {
        WebText.write(tmp.getRoot(), "H", 24, 77, "s", Map.of(3L, "cached"));
        Fixtures.WEB.put(WebText.pageUrl("H", 77), Fixtures.page(77, "fresh"));
        assertEquals("cached", WebText.loadOrFetch(tmp.getRoot(), "H", 24, 77).get(3L));
        Fixtures.WEB.put(WebText.pageUrl("H", 0), Fixtures.page(0, "zero"));
        assertTrue(WebText.loadOrFetch(tmp.getRoot(), "H", 25, 0).isEmpty());
        assertTrue(Fixtures.REQUESTS.isEmpty());
    }

    @Test
    public void loadOrFetchKeepsTheInterruptFlag() {
        WebText.retryPauseMs = 1;
        Thread.currentThread().interrupt();                            // the retry pause throws InterruptedException
        assertTrue(WebText.loadOrFetch(tmp.getRoot(), "H", 24, 77).isEmpty());
        assertTrue(Thread.interrupted());                              // re-set by loadOrFetch (and cleared here)
    }

    @Test
    public void fetchDoesNotRetryAnUnusablePage() throws Exception {
        Fixtures.WEB.put(WebText.pageUrl("H", 1102), Fixtures.page(5, "x"));
        try {
            WebText.fetch(tmp.getRoot(), "H", 24, 1102);
            fail();
        } catch (WebText.WebTextError e) {
            assertTrue(e.getMessage().contains("song 24, language H"));
        }
        assertFalse(WebText.cacheFile(tmp.getRoot(), "H", 24).exists());
    }

    @Test
    public void loadOrFetchPrefersTheCacheAndNeedsADocid() throws Exception {
        assertTrue(WebText.loadOrFetch(tmp.getRoot(), "H", 24, 0).isEmpty());
        WebText.write(tmp.getRoot(), "H", 24, 1102, "s", Map.of(3L, "cached"));
        assertEquals("cached", WebText.loadOrFetch(tmp.getRoot(), "H", 24, 0).get(3L));
        Fixtures.WEB.put(WebText.pageUrl("H", 77), Fixtures.page(77, "fresh"));
        assertEquals("fresh", WebText.loadOrFetch(tmp.getRoot(), "H", 25, 77).get(3L));
    }
}
