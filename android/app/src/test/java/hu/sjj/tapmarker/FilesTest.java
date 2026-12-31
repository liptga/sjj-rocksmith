package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertTrue;
import static org.robolectric.Shadows.shadowOf;

import android.app.Activity;
import android.content.ContentProvider;
import android.content.ContentValues;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;

import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.rules.TemporaryFolder;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowToast;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.List;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import java.util.zip.ZipOutputStream;

/** Import and export of the tap files as a zip. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class FilesTest {
    /** Stands in for the media provider of the Downloads collection: hands out one file. */
    public static class FakeMedia extends ContentProvider {
        static File target;
        static boolean refuse;
        static ContentValues inserted;

        @Override
        public boolean onCreate() {
            return true;
        }

        @Override
        public Cursor query(Uri u, String[] p, String s, String[] a, String o) {
            return null;
        }

        @Override
        public String getType(Uri u) {
            return null;
        }

        @Override
        public Uri insert(Uri u, ContentValues v) {
            inserted = v;
            return refuse ? null : Uri.parse("content://media/external/downloads/1");
        }

        @Override
        public int delete(Uri u, String s, String[] a) {
            return 0;
        }

        @Override
        public int update(Uri u, ContentValues v, String s, String[] a) {
            return 0;
        }

        @Override
        public ParcelFileDescriptor openFile(Uri u, String mode) throws FileNotFoundException {
            return ParcelFileDescriptor.open(target, ParcelFileDescriptor.MODE_READ_WRITE
                    | ParcelFileDescriptor.MODE_CREATE | ParcelFileDescriptor.MODE_TRUNCATE);
        }
    }

    @Rule
    public TemporaryFolder tmp = new TemporaryFolder();

    MainActivity a;

    @Before
    public void setUp() throws Exception {
        a = Fixtures.activity();
        FakeMedia.target = tmp.newFile("out.zip");
        FakeMedia.refuse = false;
        FakeMedia.inserted = null;
    }

    static byte[] zip(String... nameAndContent) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        try (ZipOutputStream z = new ZipOutputStream(bo)) {
            for (int i = 0; i < nameAndContent.length; i += 2) {
                String name = nameAndContent[i];
                z.putNextEntry(new ZipEntry(name));
                if (!name.endsWith("/")) {
                    z.write(nameAndContent[i + 1].getBytes(StandardCharsets.UTF_8));
                }
                z.closeEntry();
            }
        }
        return bo.toByteArray();
    }

    Uri serve(byte[] content) {
        Uri u = Uri.parse("content://docs/zip/" + System.nanoTime());
        shadowOf(a.getContentResolver()).registerInputStream(u, new ByteArrayInputStream(content));
        return u;
    }

    String read(String name) throws Exception {
        return new String(Files.readAllBytes(new File(a.dir, name).toPath()), StandardCharsets.UTF_8);
    }

    // --- import ----------------------------------------------------------------------------------------

    @Test
    public void importOverwritesTheTapFilesAndIgnoresEverythingElse() throws Exception {
        Files.write(new File(a.dir, "sjjm_H_001_marks.txt").toPath(), "old".getBytes(StandardCharsets.UTF_8));
        Uri u = serve(zip(
                "sjjm_H_001_marks.txt", "new one",
                "folder/", "",
                "folder/sjjm_H_002_marks.txt", "two",
                "sjjm_E_003_marks.txt", "wrong language",
                "notes.txt", "x",
                "sjjm_H_04_marks.txt", "short number"));
        a.importZip(u);
        assertEquals("new one", read("sjjm_H_001_marks.txt"));
        assertEquals("two", read("sjjm_H_002_marks.txt"));
        assertFalse(new File(a.dir, "sjjm_E_003_marks.txt").exists());
        assertFalse(new File(a.dir, "notes.txt").exists());
        assertFalse(new File(a.dir, "sjjm_H_04_marks.txt").exists());
        assertEquals("2 tap files imported.", ShadowToast.getTextOfLatestToast());
        Fixtures.idle();
        assertEquals("2 tap files imported (overwritten).", a.status.getText().toString());
    }

    @Test
    public void importReloadsTheOpenSong() throws Exception {
        SongIndex.Song s = IndexTest.song(1, 1, "");
        a.current = s;
        a.pcm = new short[Fixtures.SR];
        a.sampleRate = Fixtures.SR;
        a.markTimes.add(9.0);
        a.startPlay();
        a.importZip(serve(zip("sjjm_H_001_marks.txt", "  1  00:01.000  (1.000 s)\n  2  00:02.000  (2.000 s)\n")));
        assertEquals(2, a.markTimes.size());
        assertEquals(1.0, a.markTimes.get(0), 0);
        assertNull(a.player);
    }

    @Test
    public void importSkipsADirectoryNamedLikeATapFileAndTellsTheListSoonAfter() throws Exception {
        boolean[] changed = {false};
        a.adapter.registerDataSetObserver(new android.database.DataSetObserver() {
            @Override
            public void onChanged() {
                changed[0] = true;
            }
        });
        a.importZip(serve(zip("sjjm_H_005_marks.txt/", "", "sjjm_H_006_marks.txt", "six")));
        assertFalse(new File(a.dir, "sjjm_H_005_marks.txt").exists());
        assertEquals("six", read("sjjm_H_006_marks.txt"));
        assertEquals("1 tap files imported.", ShadowToast.getTextOfLatestToast());
        assertTrue(changed[0]);
    }

    @Test
    public void importWithoutAnOpenSongReloadsNothing() throws Exception {
        a.current = null;
        a.importZip(serve(zip("sjjm_H_006_marks.txt", "  1  00:01.000  (1.000 s)\n")));
        assertEquals(1, ShadowToast.shownToastCount());             // only the import's own message
        assertEquals("1 tap files imported.", ShadowToast.getTextOfLatestToast());
    }

    @Test
    public void importWithNoTapFilesInTheZip() throws Exception {
        a.importZip(serve(zip("readme.txt", "x")));
        assertEquals("0 tap files imported.", ShadowToast.getTextOfLatestToast());
    }

    @Test
    public void importReportsAnUnreadableZip() {
        Uri u = Uri.parse("content://docs/broken");
        shadowOf(a.getContentResolver()).registerInputStream(u, new InputStream() {
            @Override
            public int read() throws IOException {
                throw new IOException("disk gone");
            }
        });
        a.importZip(u);
        assertTrue(ShadowToast.getTextOfLatestToast().startsWith("Import error"));
    }

    @Test
    public void pickZipAsksForADocument() {
        a.pickZip();
        Intent started = shadowOf(a).getNextStartedActivityForResult().intent;
        assertEquals(Intent.ACTION_OPEN_DOCUMENT, started.getAction());
        assertTrue(started.hasCategory(Intent.CATEGORY_OPENABLE));
        assertEquals("*/*", started.getType());
    }

    @Test
    public void theImportButtonStartsThePicker() {
        UiTest.button(a.rootView, "Import (zip)").performClick();
        assertNotNull(shadowOf(a).getNextStartedActivityForResult());
    }

    @Test
    public void onlyAPickedFileIsImported() throws Exception {
        Uri u = serve(zip("sjjm_H_007_marks.txt", "seven"));
        ShadowToast.reset();
        a.onActivityResult(MainActivity.PICK_ZIP, Activity.RESULT_CANCELED, new Intent().setData(u));
        a.onActivityResult(MainActivity.PICK_ZIP, Activity.RESULT_OK, null);
        a.onActivityResult(MainActivity.PICK_ZIP, Activity.RESULT_OK, new Intent());
        a.onActivityResult(99, Activity.RESULT_OK, new Intent().setData(u));
        assertNull(ShadowToast.getTextOfLatestToast());         // nothing was even tried
        assertFalse(new File(a.dir, "sjjm_H_007_marks.txt").exists());
        a.onActivityResult(MainActivity.PICK_ZIP, Activity.RESULT_OK, new Intent().setData(u));
        assertEquals("seven", read("sjjm_H_007_marks.txt"));
    }

    // --- export ---------------------------------------------------------------------------------------------

    @Test
    public void shareWithoutTapFilesToasts() {
        a.shareZip();
        assertEquals("No tap files yet.", ShadowToast.getTextOfLatestToast());
        assertNull(shadowOf(a).getNextStartedActivity());
    }

    @Test
    public void shareWithAnUnlistableFolderToasts() {
        a.dir = new File(tmp.getRoot(), "no-such-folder");      // listFiles gives null
        a.shareZip();
        assertEquals("No tap files yet.", ShadowToast.getTextOfLatestToast());
    }

    @Test
    public void shareZipsEveryTapFileIntoDownloads() throws Exception {
        Robolectric.setupContentProvider(FakeMedia.class, "media");
        Files.write(new File(a.dir, "sjjm_H_001_marks.txt").toPath(), "one".getBytes(StandardCharsets.UTF_8));
        Files.write(new File(a.dir, "sjjm_H_002_marks.txt").toPath(), "two".getBytes(StandardCharsets.UTF_8));
        Files.write(new File(a.dir, "sjjm_H_001.mp3").toPath(), new byte[]{1});
        UiTest.button(a.rootView, "Tap files zip").performClick();

        String name = FakeMedia.inserted.getAsString("_display_name");
        assertTrue(name, name.matches("sjj_tap_files_\\d{8}_\\d{4}\\.zip"));
        assertEquals("application/zip", FakeMedia.inserted.getAsString("mime_type"));
        assertEquals("Download", FakeMedia.inserted.getAsString("relative_path"));

        List<String> names = new ArrayList<>();
        java.util.Map<String, String> content = new java.util.HashMap<>();
        try (ZipInputStream z = new ZipInputStream(Files.newInputStream(FakeMedia.target.toPath()))) {
            ZipEntry e;
            while ((e = z.getNextEntry()) != null) {
                names.add(e.getName());
                content.put(e.getName(), new String(z.readAllBytes(), StandardCharsets.UTF_8));
            }
        }
        java.util.Collections.sort(names);
        assertEquals(java.util.Arrays.asList("sjjm_H_001_marks.txt", "sjjm_H_002_marks.txt"), names);
        assertEquals("one", content.get("sjjm_H_001_marks.txt"));
        assertEquals("two", content.get("sjjm_H_002_marks.txt"));

        assertNull(ShadowToast.getTextOfLatestToast());
        Intent chooser = shadowOf(a).getNextStartedActivity();
        assertEquals(Intent.ACTION_CHOOSER, chooser.getAction());
        Intent send = chooser.getParcelableExtra(Intent.EXTRA_INTENT);
        assertEquals(Intent.ACTION_SEND, send.getAction());
        assertEquals("application/zip", send.getType());
        Fixtures.idle();
        assertTrue(a.status.getText().toString().startsWith("2 tap files in Downloads/sjj_tap_files_"));
    }

    @Test
    public void shareReportsAFileItCannotCreate() throws Exception {
        Robolectric.setupContentProvider(FakeMedia.class, "media");
        FakeMedia.refuse = true;
        Files.write(new File(a.dir, "sjjm_H_001_marks.txt").toPath(), "one".getBytes(StandardCharsets.UTF_8));
        a.shareZip();
        assertEquals("Zip error: cannot create the file in the Downloads folder", ShadowToast.getTextOfLatestToast());
        assertNull(shadowOf(a).getNextStartedActivity());
    }
}
