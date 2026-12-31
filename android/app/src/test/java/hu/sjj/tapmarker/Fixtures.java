package hu.sjj.tapmarker;

import android.os.Looper;

import org.json.JSONArray;
import org.json.JSONObject;
import org.robolectric.Robolectric;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLConnection;
import java.net.URLStreamHandler;
import java.util.HashMap;
import java.util.Map;
import java.util.function.BooleanSupplier;

import static org.robolectric.Shadows.shadowOf;

/** Shared helpers of the app tests: an activity, waiting for its worker threads, a fake jw.org and JSON builders. */
final class Fixtures {
    private Fixtures() {
    }

    static final int SR = 44100;

    /** The activity, with a stored calibration (so the tap screen opens without one first). */
    static MainActivity activity() {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).create().start().resume().get();
        try {
            CalibrationStore.put(a.prefs(), "TEST: fixture", new JSONObject().put("offset_ms", 10.0));
        } catch (Exception e) {
            throw new AssertionError(e);
        }
        idle();
        return a;
    }

    /** The activity without any stored calibration. */
    static MainActivity uncalibrated() {
        MainActivity a = Robolectric.buildActivity(MainActivity.class).create().start().resume().get();
        idle();
        return a;
    }

    static void idle() {
        shadowOf(Looper.getMainLooper()).idle();
    }

    /** Runs the main looper until `cond` holds (the worker threads post their results to it). */
    static void await(BooleanSupplier cond) {
        long end = System.currentTimeMillis() + 20000;
        while (!cond.getAsBoolean()) {
            if (System.currentTimeMillis() > end) {
                throw new AssertionError("timeout");
            }
            idle();
            Thread.yield();
        }
    }

    /** Lets background threads run for {@code ms} milliseconds while the looper is idled (no sleeping). */
    static void settle(long ms) {
        long end = System.nanoTime() + ms * 1_000_000L;
        while (System.nanoTime() < end) {
            idle();
            Thread.yield();
        }
    }

    /** Waits ms milliseconds without running the main looper (unlike settle), so queued results stay queued. */
    static void pause(long ms) {
        long end = System.nanoTime() + ms * 1_000_000L;
        while (System.nanoTime() < end) {
            Thread.yield();
        }
    }

    static short[] sine(double hz, double seconds) {
        short[] x = new short[(int) (seconds * SR)];
        for (int i = 0; i < x.length; i++) {
            x[i] = (short) (12000 * Math.sin(2 * Math.PI * hz * i / SR));
        }
        return x;
    }

    /** An API entry of the pub-media JSON: song `n` with markers {{startTime, pid}...} (null = no markers object). */
    static JSONObject entry(String lang, int n, String title, long size, String sum, Object[][] markers) throws Exception {
        JSONObject file = new JSONObject().put("url", "https://cdn.test/sjjm_" + lang + "_" + String.format("%03d", n) + ".mp3");
        if (sum != null) {
            file.put("checksum", sum);
        }
        JSONObject o = new JSONObject().put("title", title).put("filesize", size).put("file", file);
        if (markers != null) {
            JSONArray ma = new JSONArray();
            for (Object[] m : markers) {
                JSONObject c = new JSONObject().put("startTime", m[0]);
                if (m[1] != null) {
                    c.put("mepsParagraphId", m[1]);
                }
                ma.put(c);
            }
            o.put("markers", new JSONObject().put("markers", ma));
        }
        return o;
    }

    /** An invented song page of document `docid`: the title (pid 2) and one paragraph per line (pid 3, 4, ...). */
    static byte[] page(long docid, String... lines) {
        StringBuilder sb = new StringBuilder("<html><body data-docid=\"" + docid + "\"><h1 id=\"p2\" data-pid=\"2\">Title</h1>");
        for (int i = 0; i < lines.length; i++) {
            sb.append("<p id=\"p").append(3 + i).append("\" data-pid=\"").append(3 + i).append("\">").append(lines[i]).append("</p>");
        }
        return sb.append("</body></html>").toString().getBytes(java.nio.charset.StandardCharsets.UTF_8);
    }

    /** An invented song document of an EPUB: the docId-N body class, the title (pid 2) and one paragraph per line. */
    static String xhtml(long docid, String... lines) {
        StringBuilder sb = new StringBuilder("<html><body class=\"docId-" + docid + "\"><h1 id=\"p2\" data-pid=\"2\">Title</h1>");
        for (int i = 0; i < lines.length; i++) {
            sb.append("<p id=\"p").append(3 + i).append("\" data-pid=\"").append(3 + i).append("\">").append(lines[i]).append("</p>");
        }
        return sb.append("</body></html>").toString();
    }

    /** A tiny invented EPUB (a zip): OEBPS/content.opf and the given member name -> content pairs. */
    static byte[] epub(String... nameAndContent) throws IOException {
        java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
        try (java.util.zip.ZipOutputStream z = new java.util.zip.ZipOutputStream(bo)) {
            z.putNextEntry(new java.util.zip.ZipEntry("OEBPS/content.opf"));
            z.write("<package/>".getBytes(java.nio.charset.StandardCharsets.UTF_8));
            z.closeEntry();
            for (int i = 0; i < nameAndContent.length; i += 2) {
                z.putNextEntry(new java.util.zip.ZipEntry("OEBPS/" + nameAndContent[i]));
                z.write(nameAndContent[i + 1].getBytes(java.nio.charset.StandardCharsets.UTF_8));
                z.closeEntry();
            }
        }
        return bo.toByteArray();
    }

    /** Puts the EPUB API answer and the EPUB of `lang` on the fake server. */
    static void serveEpub(String lang, byte[] epub) {
        String url = "https://cdn.test/sjj_" + lang + ".epub";
        WEB.put(String.format(java.util.Locale.US, WebText.EPUB_API, lang),
                ("{\"files\":{\"" + lang + "\":{\"EPUB\":[{\"file\":{\"url\":\"" + url + "\"}}]}}}")
                        .getBytes(java.nio.charset.StandardCharsets.UTF_8));
        WEB.put(url, epub);
    }

    static String index(String lang, JSONObject... entries) throws Exception {
        JSONArray arr = new JSONArray();
        for (JSONObject e : entries) {
            arr.put(e);
        }
        return new JSONObject().put("files", new JSONObject().put(lang, new JSONObject().put("MP3", arr))).toString();
    }

    // --- fake network -------------------------------------------------------------------------------

    /** URL -> body; a missing URL (or one mapped to null) fails with an IOException. */
    static final Map<String, byte[]> WEB = new HashMap<>();
    /** Every URL read since installWeb, in order (failed reads too). */
    static final java.util.List<String> REQUESTS = java.util.Collections.synchronizedList(new java.util.ArrayList<>());
    static boolean installed;

    static synchronized void installWeb() {
        WEB.clear();
        REQUESTS.clear();
        if (installed) {
            return;
        }
        installed = true;
        URL.setURLStreamHandlerFactory(proto -> proto.equals("https") ? new URLStreamHandler() {
            @Override
            protected URLConnection openConnection(URL u) {
                return new HttpURLConnection(u) {
                    @Override
                    public void disconnect() {
                        // Intentionally empty: the fake connection needs no work here.
                    }

                    @Override
                    public boolean usingProxy() {
                        return false;
                    }

                    @Override
                    public void connect() {
                        // Intentionally empty: the fake connection needs no work here.
                    }

                    @Override
                    public java.io.InputStream getInputStream() throws IOException {
                        REQUESTS.add(u.toString());
                        byte[] b = WEB.get(u.toString());
                        if (b == null) {
                            throw new IOException("404 " + u);
                        }
                        return new java.io.ByteArrayInputStream(b);
                    }
                };
            }
        } : null);
    }
}
