package hu.sjj.tapmarker;

import org.json.JSONObject;

import android.util.SparseArray;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.time.LocalDate;
import java.time.ZoneId;
import java.util.HashMap;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;
import java.util.TreeSet;
import java.util.function.Consumer;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * The lyric lines of the songs, the Java twin of tools/sjjrs/webtext.py: the songbook's EPUB (one download per
 * language, sjj_LANG.epub in the app's files directory, its link from the media API) holds one OEBPS/DOCID.xhtml per
 * song with one data-pid paragraph per printed line. A song the EPUB lacks (Hungarian 159-164) is read from its public
 * page https://www.jw.org/finder?wtlocale=LANG&amp;docid=DOCID instead. The parsed lines are cached as
 * sjjm_LANG_NNN_text.json in the app's files directory (same format as the PC cache).
 */
final class WebText {
    /** The media API answer with the link of the EPUB; %1$s = the language. */
    static final String EPUB_API = "https://b.jw-cdn.org/apis/pub-media/GETPUBMEDIALINKS?output=json&pub=sjj"
            + "&fileformat=EPUB&alllangs=0&langwritten=%1$s&txtCMSLang=%1$s";
    static final String FINDER = "https://www.jw.org/finder?wtlocale=%s&docid=%d";
    static final long TITLE_PID = 2;                 // the song title is not a printed line: dropped
    static final int RETRIES = 2;                    // after the first attempt; the pause grows 2 s, 4 s
    /** Pauses in ms (fields so that the tests can set them to 0). */
    static long pauseMs = 1000;
    static long retryPauseMs = 2000;

    private static final Pattern P = Pattern.compile("<p\\b([^>]*)>(.*?)</p\\s*>", Pattern.DOTALL | Pattern.CASE_INSENSITIVE);
    private static final Pattern PID = Pattern.compile("\\bdata-pid\\s*=\\s*[\"']?(\\d+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern DOCID = Pattern.compile("\\bdata-docid\\s*=\\s*[\"']?(\\d+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern BODY_DOCID = Pattern.compile(
            "<body\\b[^>]*\\bclass\\s*=\\s*[\"'][^\"']*\\bdocId-(\\d+)", Pattern.CASE_INSENSITIVE);
    private static final Pattern TAG = Pattern.compile("<[^>]*>");
    private static final Pattern ENTITY = Pattern.compile("&(#[xX][0-9a-fA-F]+|#\\d+|[A-Za-z][A-Za-z0-9]*);");
    private static final Pattern SPACES = Pattern.compile("[\\s\\u00A0\\u0085\\u1680\\u2000-\\u200A\\u2028\\u2029\\u202F\\u205F\\u3000]+");

    /** The names of the HTML entities U+00A0..U+00FF in order. */
    private static final String[] LATIN1 = ("nbsp iexcl cent pound curren yen brvbar sect uml copy ordf laquo not shy reg macr "
            + "deg plusmn sup2 sup3 acute micro para middot cedil sup1 ordm raquo frac14 frac12 frac34 iquest "
            + "Agrave Aacute Acirc Atilde Auml Aring AElig Ccedil Egrave Eacute Ecirc Euml Igrave Iacute Icirc Iuml "
            + "ETH Ntilde Ograve Oacute Ocirc Otilde Ouml times Oslash Ugrave Uacute Ucirc Uuml Yacute THORN szlig "
            + "agrave aacute acirc atilde auml aring aelig ccedil egrave eacute ecirc euml igrave iacute icirc iuml "
            + "eth ntilde ograve oacute ocirc otilde ouml divide oslash ugrave uacute ucirc uuml yacute thorn yuml").split(" ");

    private WebText() {
    }

    /**
     * Songs read from their page although the EPUB has them (the twin of the config text.page_songs): the EPUB breaks
     * two printed lines of Hungarian song 35 differently from the page and the score. Remove when the EPUB is fixed.
     */
    static boolean pageOnly(String lang, int n) {
        return "H".equals(lang) && n == 35;
    }

    /** The "source" of the cache file; "" when missing or unreadable. */
    static String cachedSource(File dir, String lang, int n) {
        try {
            String txt = new String(Files.readAllBytes(cacheFile(dir, lang, n).toPath()), StandardCharsets.UTF_8);
            return new JSONObject(txt).optString("source", "");
        } catch (Exception e) {
            return "";
        }
    }

    /** True when the song has no usable cache file, or a page-only song's file came from the EPUB. */
    static boolean needsFetch(File dir, String lang, int n) {
        return load(dir, lang, n) == null
                || (pageOnly(lang, n) && cachedSource(dir, lang, n).toLowerCase(Locale.ROOT).endsWith(".epub"));
    }

    /** A page that cannot be used; the message names the song, the language and the URL. */
    static class WebTextError extends IOException {
        WebTextError(String message) {
            super(message);
        }
    }

    static String pageUrl(String lang, long docid) {
        return String.format(Locale.US, FINDER, lang, docid);
    }

    static File cacheFile(File dir, String lang, int n) {
        return new File(dir, String.format(Locale.US, "sjjm_%s_%03d_text.json", lang, n));
    }

    private static int named(String name) {
        for (int i = 0; i < LATIN1.length; i++) {
            if (LATIN1[i].equals(name)) {
                return 160 + i;
            }
        }
        switch (name) {
            case "amp": return '&';
            case "lt": return '<';
            case "gt": return '>';
            case "quot": return '"';
            case "apos": return '\'';
            case "Odblac": return 0x150;
            case "odblac": return 0x151;
            case "Udblac": return 0x170;
            case "udblac": return 0x171;
            case "ndash": return 0x2013;
            case "mdash": return 0x2014;
            case "lsquo": return 0x2018;
            case "rsquo": return 0x2019;
            case "sbquo": return 0x201A;
            case "ldquo": return 0x201C;
            case "rdquo": return 0x201D;
            case "bdquo": return 0x201E;
            case "hellip": return 0x2026;
            case "euro": return 0x20AC;
            default: return -1;
        }
    }

    private static int parseCp(String s, int radix) {
        try {
            return Integer.parseInt(s, radix);
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    /** Decodes numeric and the common named HTML entities; an unknown one stays as it is. */
    static String unescape(String s) {
        Matcher m = ENTITY.matcher(s);
        StringBuilder sb = new StringBuilder();
        int last = 0;
        while (m.find()) {
            String g = m.group(1);
            int cp;
            if (g.startsWith("#x") || g.startsWith("#X")) {
                cp = parseCp(g.substring(2), 16);
            } else if (g.startsWith("#")) {
                cp = parseCp(g.substring(1), 10);
            } else {
                cp = named(g);
            }
            sb.append(s, last, m.start());
            if (cp < 0 || cp > 0x10FFFF) {
                sb.append(m.group());
            } else {
                sb.appendCodePoint(cp);
            }
            last = m.end();
        }
        return sb.append(s, last, s.length()).toString();
    }

    /**
     * {pid: text} of a song page in print order: tags stripped, entities decoded, whitespace collapsed, empty
     * paragraphs and the title (pid 2) dropped. Fails loudly: no data-pid, another document than `docid` or no
     * paragraph left -> WebTextError naming the song, the language and the URL.
     */
    static Map<Long, String> parse(String html, long docid, String lang, int n, String url) throws WebTextError {
        String where = "song " + n + ", language " + lang + ", " + (url != null ? url : pageUrl(lang, docid));
        if (!PID.matcher(html).find()) {
            throw new WebTextError("no data-pid in the page (" + where + ")");
        }
        TreeSet<String> ids = new TreeSet<>();
        Matcher dm = DOCID.matcher(html);
        while (dm.find()) {
            ids.add(dm.group(1));
        }
        if (ids.size() != 1 || !ids.contains(String.valueOf(docid))) {
            throw new WebTextError("the page is document " + (ids.isEmpty() ? "?" : ids) + ", not " + docid
                    + " (" + where + ")");
        }
        Map<Long, String> out = paragraphs(html);
        if (out.isEmpty()) {
            throw new WebTextError("no paragraph text left in the page (" + where + ")");
        }
        return out;
    }

    private static Map<Long, String> paragraphs(String html) {
        Map<Long, String> out = new LinkedHashMap<>();
        Matcher m = P.matcher(html);
        while (m.find()) {
            Matcher pm = PID.matcher(m.group(1));
            if (!pm.find() || Long.parseLong(pm.group(1)) == TITLE_PID) {
                continue;
            }
            String text = SPACES.matcher(unescape(TAG.matcher(m.group(2)).replaceAll(""))).replaceAll(" ").trim();
            if (!text.isEmpty()) {
                out.put(Long.parseLong(pm.group(1)), text);
            }
        }
        return out;
    }

    /**
     * {pid: text} of an EPUB song document in print order (the rules of parse); the document is identified by the
     * docId-N class of its body. Fails loudly (WebTextError naming the song, the language and the docid).
     */
    static Map<Long, String> parseXhtml(String xhtml, long docid, String lang, int n) throws WebTextError {
        String where = "song " + n + ", language " + lang + ", OEBPS/" + docid + ".xhtml";
        TreeSet<String> ids = new TreeSet<>();
        Matcher dm = BODY_DOCID.matcher(xhtml);
        while (dm.find()) {
            ids.add(dm.group(1));
        }
        if (ids.size() != 1 || !ids.contains(String.valueOf(docid))) {
            throw new WebTextError("the document is " + (ids.isEmpty() ? "?" : ids) + ", not " + docid
                    + " (no docId-" + docid + " body class; " + where + ")");
        }
        Map<Long, String> out = paragraphs(xhtml);
        if (out.isEmpty()) {
            throw new WebTextError("no paragraph text left in the document (" + where + ")");
        }
        return out;
    }

    /** {pid: text} of the cache file; null when it is missing, corrupt or incomplete. Never throws. */
    static Map<Long, String> load(File dir, String lang, int n) {
        try {
            String txt = new String(Files.readAllBytes(cacheFile(dir, lang, n).toPath()), StandardCharsets.UTF_8);
            JSONObject paras = new JSONObject(txt).getJSONObject("paragraphs");
            Map<Long, String> out = new LinkedHashMap<>();
            for (Iterator<String> it = paras.keys(); it.hasNext();) {
                String k = it.next();
                Object v = paras.get(k);
                if (!(v instanceof String) || ((String) v).isEmpty()) {
                    return null;
                }
                out.put(Long.parseLong(k), (String) v);
            }
            return out.isEmpty() ? null : out;
        } catch (Exception e) {
            return null;
        }
    }

    static void write(File dir, String lang, int n, long docid, String source, Map<Long, String> paras)
            throws Exception {
        JSONObject p = new JSONObject();
        for (Map.Entry<Long, String> e : paras.entrySet()) {
            p.put(String.valueOf(e.getKey()), e.getValue());
        }
        JSONObject doc = new JSONObject().put("lang", lang).put("song", n).put("docid", docid)
                .put("fetched", LocalDate.now(ZoneId.systemDefault()).toString()).put("source", source).put("paragraphs", p);
        File f = cacheFile(dir, lang, n);
        File part = new File(f.getPath() + ".part");
        Files.write(part.toPath(), doc.toString(1).getBytes(StandardCharsets.UTF_8));
        Files.move(part.toPath(), f.toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    /** Fetches and parses the page of the song (at most RETRIES retries with a growing pause) and caches it. */
    static Map<Long, String> fetch(File dir, String lang, int n, long docid) throws Exception {
        String url = pageUrl(lang, docid);
        for (int attempt = 0;; attempt++) {
            try {
                HttpURLConnection c = MainActivity.open(url);
                byte[] body = MainActivity.readAll(c);
                String finalUrl = c.getURL().toString();                 // after redirects; never null
                Map<Long, String> paras = parse(new String(body, StandardCharsets.UTF_8), docid, lang, n, finalUrl);
                write(dir, lang, n, docid, finalUrl, paras);
                return paras;
            } catch (WebTextError e) {
                throw e;
            } catch (IOException e) {
                if (attempt >= RETRIES) {
                    throw e;
                }
                Thread.sleep(retryPauseMs * (attempt + 1));
            }
        }
    }

    static File epubFile(File dir, String lang) {
        return new File(dir, "sjj_" + lang + ".epub");
    }

    /** True when `f` opens as a zip and has OEBPS/content.opf. */
    static boolean validEpub(File f) {
        try (ZipFile z = new ZipFile(f)) {                              // a missing file or a directory: IOException
            return z.getEntry("OEBPS/content.opf") != null;
        } catch (IOException e) {
            return false;
        }
    }

    /** The link of the language's EPUB from the media API answer: files[lang].EPUB[0].file.url. */
    static String epubUrl(String apiJson, String lang) throws WebTextError {
        try {
            return new JSONObject(apiJson).getJSONObject("files").getJSONObject(lang).getJSONArray("EPUB")
                    .getJSONObject(0).getJSONObject("file").getString("url");
        } catch (Exception e) {
            throw new WebTextError("no EPUB link for language " + lang + " in the media API answer");
        }
    }

    /** The valid EPUB of the language in `dir`, downloaded (atomic .part + move) when missing or invalid. */
    static File ensureEpub(File dir, String lang) throws IOException {
        File f = epubFile(dir, lang);
        if (validEpub(f)) {
            return f;
        }
        String api = String.format(Locale.US, EPUB_API, lang);
        String url = epubUrl(new String(MainActivity.readAll(MainActivity.open(api)), StandardCharsets.UTF_8), lang);
        File part = new File(f.getPath() + ".part");
        Files.write(part.toPath(), MainActivity.readAll(MainActivity.open(url)));
        if (!validEpub(part)) {
            Files.deleteIfExists(part.toPath());
            throw new WebTextError("the downloaded EPUB is not valid (" + url + ")");
        }
        Files.move(part.toPath(), f.toPath(), StandardCopyOption.REPLACE_EXISTING);
        return f;
    }

    /** The song from the EPUB (parsed and cached), or null when the EPUB has no member for its docid. */
    static Map<Long, String> fromEpub(ZipFile z, File dir, String lang, int n, long docid) throws Exception {
        ZipEntry e = pageOnly(lang, n) ? null : z.getEntry("OEBPS/" + docid + ".xhtml");
        if (e == null) {
            return null;
        }
        byte[] raw;
        try (InputStream in = z.getInputStream(e)) {
            java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
            MainActivity.copy(in, bo);
            raw = bo.toByteArray();
        }
        Map<Long, String> paras = parseXhtml(new String(raw, StandardCharsets.UTF_8), docid, lang, n);
        write(dir, lang, n, docid, "epub:" + epubFile(dir, lang).getName(), paras);
        return paras;
    }

    /**
     * Caches the missing songs of `ids` (song number -> docid): from the EPUB (downloaded once), a song without a
     * member from its page (pause between two page requests). Returns the error text or null.
     */
    static String downloadAll(File dir, String lang, String langName, SparseArray<Long> ids, Consumer<String> say)
            throws InterruptedException {
        int missing = countMissing(dir, lang, ids);
        if (missing == 0) {
            return null;
        }
        say.accept("Downloading the " + langName + " songbook EPUB...");
        Tally t = new Tally(dir, lang, langName, say);
        try (ZipFile z = new ZipFile(ensureEpub(dir, lang))) {
            for (int i = 0; i < ids.size(); i++) {
                int n = ids.keyAt(i);
                if (n > 164 || !needsFetch(dir, lang, n)) {
                    continue;
                }
                fetchSong(z, n, ids.valueAt(i), t);
            }
        } catch (IOException e) {
            return "no EPUB: " + e.getMessage();
        }
        return t.failed == 0 ? null : t.failed + " of " + missing + " texts failed: " + t.first;
    }

    /** Failure and page-request counters of one {@link #downloadAll} run. */
    private static final class Tally {
        final File dir;
        final String lang;
        final String langName;
        final Consumer<String> say;
        int failed;
        int pages;
        String first;

        Tally(File dir, String lang, String langName, Consumer<String> say) {
            this.dir = dir;
            this.lang = lang;
            this.langName = langName;
            this.say = say;
        }
    }

    private static int countMissing(File dir, String lang, SparseArray<Long> ids) {
        int missing = 0;
        for (int i = 0; i < ids.size(); i++) {
            if (ids.keyAt(i) <= 164 && needsFetch(dir, lang, ids.keyAt(i))) {
                missing++;
            }
        }
        return missing;
    }

    /** Caches one song from the EPUB, else from its page; a failure is only counted in `t`. */
    private static void fetchSong(ZipFile z, int n, long docid, Tally t) throws InterruptedException {
        try {
            if (fromEpub(z, t.dir, t.lang, n, docid) == null) {
                if (t.pages++ > 0) {
                    Thread.sleep(pauseMs);
                }
                t.say.accept("Downloading the " + t.langName + " texts: song " + n);
                fetch(t.dir, t.lang, n, docid);
            }
        } catch (InterruptedException e) {
            throw e;
        } catch (Exception e) {
            t.failed++;
            if (t.first == null) {
                t.first = e.getMessage();
            }
        }
    }

    /** The song from the downloaded EPUB, or an empty map when there is no valid EPUB or it lacks the song. */
    private static Map<Long, String> fromCachedEpub(File dir, String lang, int n, long docid) throws Exception {
        if (!validEpub(epubFile(dir, lang))) {
            return new HashMap<>();
        }
        try (ZipFile z = new ZipFile(epubFile(dir, lang))) {
            Map<Long, String> m = fromEpub(z, dir, lang, n, docid);
            return m == null ? new HashMap<>() : m;
        }
    }

    /** The cached lines, or (when `docid` is known) the fetched ones; empty when neither works. */
    static Map<Long, String> loadOrFetch(File dir, String lang, int n, long docid) {
        Map<Long, String> m = needsFetch(dir, lang, n) ? null : load(dir, lang, n);
        if (m == null && docid > 0) {
            try {
                m = fromCachedEpub(dir, lang, n, docid);
                if (m.isEmpty()) {
                    m = fetch(dir, lang, n, docid);
                }
            } catch (InterruptedException e) {
                Thread.currentThread().interrupt();
            } catch (Exception e) {
                m = null;
            }
        }
        return m != null ? m : new HashMap<>();
    }
}
