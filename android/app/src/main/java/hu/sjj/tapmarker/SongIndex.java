package hu.sjj.tapmarker;

import android.util.SparseArray;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Locale;

/** The song index: the song and marker types and parsing of the jw.org index JSON (the lyric lines: WebText). No UI. */
final class SongIndex {
    static final String K_FILES = "files";
    static final String SJJM_PREFIX = "sjjm_";
    static final int MAX_SONG = 499;
    private static final String K_DOCID = "docid";

    private SongIndex() {
    }

    /** A marker of the jw.org API: the printed line (meps paragraph) that is sung from `start` on. */
    static class Cue {
        double start;
        long pid;
    }

    static class Song {
        int n;
        String title;
        String url;
        String md5;
        long docid;                 // the web page of the song (WebText); 0 when the entry has none
        long size;

        String stem() {
            return String.format(Locale.US, "sjjm_%s_%03d", MainActivity.TAP_LANG, n);
        }
    }

    static double tsec(String hms) {
        String[] p = hms.split(":");
        return Integer.parseInt(p[0]) * 3600 + Integer.parseInt(p[1]) * 60 + Double.parseDouble(p[2]);
    }

    /** The songs (ascending) of the recordings' language in the index JSON. */
    static List<Song> parseSongs(String json) throws Exception {
        String tap = MainActivity.TAP_LANG;
        JSONArray arr = new JSONObject(json).getJSONObject(K_FILES).getJSONObject(tap).getJSONArray("MP3");
        List<Song> list = new ArrayList<>();
        java.util.regex.Pattern songFile = java.util.regex.Pattern.compile(SJJM_PREFIX + tap + "_(\\d{3})\\.mp3$");
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.getJSONObject(i);
            JSONObject fo = o.getJSONObject("file");
            String url = fo.getString("url");
            java.util.regex.Matcher m = songFile.matcher(url);
            // 500 and up are audio narrations, not songs
            if (m.find() && Integer.parseInt(m.group(1)) <= MAX_SONG) {
                Song s = new Song();
                s.n = Integer.parseInt(m.group(1));
                s.title = o.getString("title");
                s.url = url;
                s.size = o.getLong("filesize");
                s.md5 = fo.optString("checksum", "");
                s.docid = o.optLong(K_DOCID, 0);
                list.add(s);
            }
        }
        Collections.sort(list, (a, c) -> Integer.compare(a.n, c.n));
        return list;
    }

    /**
     * Fills `titles`, `cues` and `docids` (song number -> docid of its web page; absent when the entry has none) from
     * the index JSON of language `lang` (they may be partly filled on an error).
     */
    static void parseLang(String json, String lang, SparseArray<String> titles, SparseArray<List<Cue>> cues,
            SparseArray<Long> docids) throws Exception {
        JSONArray arr = new JSONObject(json).getJSONObject(K_FILES).getJSONObject(lang).getJSONArray("MP3");
        java.util.regex.Pattern pat = java.util.regex.Pattern.compile(SJJM_PREFIX + lang + "_(\\d{3})\\.mp3$");
        for (int i = 0; i < arr.length(); i++) {
            JSONObject o = arr.getJSONObject(i);
            java.util.regex.Matcher m = pat.matcher(o.getJSONObject("file").getString("url"));
            if (!m.find()) {
                continue;
            }
            int n = Integer.parseInt(m.group(1));
            titles.put(n, o.getString("title"));
            if (o.optLong(K_DOCID, 0) > 0) {
                docids.put(n, o.getLong(K_DOCID));
            }
            List<Cue> l = new ArrayList<>();
            JSONObject mk = o.optJSONObject("markers");
            JSONArray ma = mk != null ? mk.optJSONArray("markers") : null;
            for (int k = 0; ma != null && k < ma.length(); k++) {
                JSONObject c = ma.getJSONObject(k);
                if (c.has("mepsParagraphId")) {
                    Cue cue = new Cue();
                    cue.start = tsec(c.getString("startTime"));
                    cue.pid = c.getLong("mepsParagraphId");
                    l.add(cue);
                }
            }
            Collections.sort(l, (a, b) -> Double.compare(a.start, b.start));
            cues.put(n, l);
        }
    }
}
