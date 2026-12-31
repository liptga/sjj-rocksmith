package hu.sjj.tapmarker;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.file.Files;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

/** The zip of the tap files: writing all tap files into one, and reading an imported one. No Android state. */
final class TapZip {
    static final java.util.regex.Pattern MARKS_NAME = java.util.regex.Pattern.compile(
            SongIndex.SJJM_PREFIX + MainActivity.TAP_LANG + "_\\d{3}_marks\\.txt");

    private TapZip() {
    }

    /** Overwrites the tap files in dir with the sjjm_H_NNN_marks.txt entries of the zip (others are ignored); returns their count. */
    static int importInto(InputStream in, File dir) throws IOException {
        int n = 0;
        try (ZipInputStream z = new ZipInputStream(in)) {
            ZipEntry e;
            while ((e = z.getNextEntry()) != null) {
                String name = new File(e.getName()).getName();
                if (e.isDirectory() || !MARKS_NAME.matcher(name).matches()) {
                    continue;
                }
                java.io.ByteArrayOutputStream bo = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[1 << 14];
                int r;
                while ((r = z.read(buf)) > 0) {
                    bo.write(buf, 0, r);
                }
                Files.write(new File(dir, name).toPath(), bo.toByteArray());
                n++;
            }
        }
        return n;
    }

    /** Writes the given files as the entries of a zip into out (closes it). */
    static void write(OutputStream out, File[] files) throws IOException {
        try (ZipOutputStream z = new ZipOutputStream(out)) {
            for (File f : files) {
                z.putNextEntry(new ZipEntry(f.getName()));
                z.write(Files.readAllBytes(f.toPath()));
                z.closeEntry();
            }
        }
    }
}
