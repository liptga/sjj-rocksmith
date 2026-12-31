package hu.sjj.tapmarker;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNotSame;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

import java.util.ArrayList;
import java.util.List;

/** Mutation step 204: exact geometry, pixels and texts of TapView.onDraw, seen through a recording canvas. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 34)
public class TapViewDrawTest {
    static final int W = 600, H = 400, FRAMES = 10;
    static final double HOP = 0.5, OFFSET = 0.25;

    /** A canvas that only records what onDraw asks it to do. */
    static class Rec extends Canvas {
        int colors;
        int bitmaps;
        Bitmap bitmap;
        Rect src, dst;
        Paint bitmapPaint;
        final List<float[]> lines = new ArrayList<>();
        final List<Paint> linePaints = new ArrayList<>();
        final List<float[]> rects = new ArrayList<>();
        final List<Integer> rectColors = new ArrayList<>();
        final List<String> texts = new ArrayList<>();
        final List<float[]> textPos = new ArrayList<>();
        int lastColor;

        Rec(Bitmap b) {
            super(b);
        }

        @Override
        public void drawColor(int color) {
            colors++;
            lastColor = color;
        }

        @Override
        public void drawBitmap(Bitmap b, Rect s, Rect d, Paint p) {
            bitmaps++;
            bitmap = b;
            src = new Rect(s);
            dst = new Rect(d);
            bitmapPaint = p;
        }

        @Override
        public void drawLine(float x0, float y0, float x1, float y1, Paint p) {
            lines.add(new float[] {x0, y0, x1, y1});
            linePaints.add(p);
        }

        @Override
        public void drawRect(float l, float t, float r, float b, Paint p) {
            rects.add(new float[] {l, t, r, b});
            rectColors.add(p.getColor());
        }

        @Override
        public void drawText(String s, float x, float y, Paint p) {
            texts.add(s);
            textPos.add(new float[] {x, y});
        }
    }

    MainActivity a;
    int[] invalidations = new int[1];
    TapView tv;

    @Before
    public void setUp() {
        a = Fixtures.activity();
        a.showTapScreen();
        tv = new TapView(a, a) {
            @Override
            public void postInvalidateOnAnimation() {
                invalidations[0]++;
            }
        };
        tv.layout(0, 0, W, H);
    }

    Spectrogram.Spec spec() {
        Spectrogram.Spec sp = new Spectrogram.Spec();
        sp.frames = FRAMES;
        sp.hopSec = HOP;
        sp.offsetSec = OFFSET;
        sp.data = new byte[FRAMES * Spectrogram.ROWS];
        for (int f = 0; f < FRAMES; f++) {
            for (int r = 0; r < Spectrogram.ROWS; r++) {
                sp.data[f * Spectrogram.ROWS + r] = (byte) (100 + (f * 7 + r) % 150);
            }
        }
        return sp;
    }

    Rec draw() {
        Rec c = new Rec(Bitmap.createBitmap(W, H, Bitmap.Config.ARGB_8888));
        tv.onDraw(c);
        return c;
    }

    @Test
    public void spectrogramPixelsAreMappedFlippedAndBlackOutsideTheSong() {
        a.spec = spec();
        a.viewPos = 2.0;
        Rec c = draw();
        assertEquals(1, c.colors);
        assertEquals(Color.BLACK, c.lastColor);
        assertEquals(1, invalidations[0]);
        assertEquals(W / 2, tv.bw);
        assertEquals(tv.bw * Spectrogram.ROWS, tv.px.length);

        boolean sawZero = false, sawEnd = false;
        for (int pass = 0; pass < 2; pass++) {
            boolean sawNegative = false;
            double vp = pass == 0 ? 2.0 : 0.0;
            a.viewPos = vp;
            Bitmap first = tv.bmp;
            c = draw();
            assertSame(first, tv.bmp);                       // same width: the bitmap is reused
            for (int x = 0; x < tv.bw; x++) {
                double t = vp + ((x + 0.5) * W / tv.bw - W / 3.0) / (W / 6.0);
                int f = (int) Math.round((t - OFFSET) / HOP);
                sawZero |= f == 0;
                sawEnd |= f == FRAMES;
                sawNegative |= f < 0;
                for (int y = 0; y < Spectrogram.ROWS; y++) {
                    int want = f < 0 || f >= FRAMES ? 0xFF000000
                            : Spectrogram.PAL[a.spec.data[f * Spectrogram.ROWS + (Spectrogram.ROWS - 1 - y)] & 0xff];
                    assertEquals("x=" + x + " y=" + y, want, tv.px[y * tv.bw + x]);
                }
            }
            if (pass == 1) {
                assertTrue(sawNegative);
            }
        }
        assertTrue(sawZero);
        assertTrue(sawEnd);
        assertEquals(tv.px[0], tv.bmp.getPixel(0, 0));
        assertEquals(tv.px[5 * tv.bw + 1], tv.bmp.getPixel(1, 5));
        assertEquals(tv.px[(Spectrogram.ROWS - 1) * tv.bw + 7], tv.bmp.getPixel(7, Spectrogram.ROWS - 1));
        assertNotEquals0(tv.bmp.getPixel(0, 0));

        assertEquals(1, c.bitmaps);
        assertSame(tv.bmp, c.bitmap);
        assertSame(tv.paint, c.bitmapPaint);
        assertEquals(new Rect(0, 0, tv.bw, Spectrogram.ROWS), c.src);
        assertEquals(new Rect(0, 0, W, H), c.dst);

        Bitmap before = tv.bmp;
        tv.layout(0, 0, 800, H);
        c = draw();
        assertEquals(400, tv.bw);
        assertNotSame(before, tv.bmp);
        assertEquals(400 * Spectrogram.ROWS, tv.px.length);
        assertEquals(new Rect(0, 0, 800, H), c.dst);
    }

    static void assertNotEquals0(int v) {
        assertTrue(v != 0);
    }

    @Test
    public void tapLinesSelectionAndTheTextPanel() {
        a.viewPos = 2.0;
        double[] ts = {-0.5, 0.0, 1.0, 2.1, 6.0, 6.5};
        for (double t : ts) {
            a.markTimes.add(t);
        }
        Rec c = draw();
        assertEquals(0, c.bitmaps);                           // no spectrogram: no bitmap

        // lines: 0.0 sits at x = 0 and 6.0 at x = W (both kept), -0.5 and 6.5 are off screen
        assertEquals(5, c.lines.size());
        float[][] want = {{0, 0, 0, H}, {100, 0, 100, H}, {210, 0, 210, H}, {600, 0, 600, H}, {200, 0, 200, H}};
        Paint[] paints = {tv.markLine, tv.markLine, tv.selLine, tv.markLine, tv.nowLine};
        for (int i = 0; i < want.length; i++) {
            for (int k = 0; k < 4; k++) {
                assertEquals("line " + i + "." + k, want[i][k], c.lines.get(i)[k], 1e-3);
            }
            assertSame("paint " + i, paints[i], c.linePaints.get(i));
        }

        // dark panel above the bottom panel
        float lh = tv.label.getTextSize() * 1.3f;
        float ph = a.panelHeight();
        float top = H - ph - lh * 4.2f;
        assertEquals(1, c.rects.size());
        assertEquals(0, c.rects.get(0)[0], 1e-3);
        assertEquals(top, c.rects.get(0)[1], 1e-2);
        assertEquals(W, c.rects.get(0)[2], 1e-3);
        assertEquals(H - ph, c.rects.get(0)[3], 1e-3);
        assertEquals(Color.argb(170, 0, 0, 0), (int) c.rectColors.get(0));

        // header + the last three taps
        assertEquals(4, c.texts.size());
        assertEquals("6 taps  " + Marks.fmt(2.0) + "  ▶ #4", c.texts.get(0));
        assertEquals(a.dp(10), c.textPos.get(0)[0], 1e-3);
        assertEquals(top + lh, c.textPos.get(0)[1], 1e-2);
        for (int k = 0; k < 3; k++) {
            assertEquals(a.markText(3 + k).trim(), c.texts.get(1 + k));
            assertEquals(a.dp(10), c.textPos.get(1 + k)[0], 1e-3);
            assertEquals(top + lh * (2 + k), c.textPos.get(1 + k)[1], 1e-2);
        }
    }

    @Test
    public void firstTapSelectedAndFewTapsListedFromTheStart() {
        a.viewPos = 0.0;
        a.markTimes.add(0.0);
        a.markTimes.add(3.0);
        Rec c = draw();
        assertEquals("2 taps  " + Marks.fmt(0.0) + "  ▶ #1", c.texts.get(0));
        assertEquals(3, c.texts.size());
        float lh = tv.label.getTextSize() * 1.3f;
        float top = H - a.panelHeight() - lh * 4.2f;
        assertEquals(top + lh * 2, c.textPos.get(1)[1], 1e-2);
        assertEquals(top + lh * 3, c.textPos.get(2)[1], 1e-2);
        assertEquals(a.markText(0).trim(), c.texts.get(1));
        assertSame(tv.selLine, c.linePaints.get(0));
        assertSame(tv.markLine, c.linePaints.get(1));
    }

    @Test
    public void whilePlayingNothingIsSelectedAndAZeroSampleRateKeepsThePosition() {
        a.pcm = new short[Fixtures.SR * 4];
        a.markTimes.add(1.0);
        a.viewPos = 1.0;
        Player p = new Player(a, a.pcm, Fixtures.SR, 0) {
            @Override
            double heard(long nano) {
                return 3.0 * Fixtures.SR;
            }
        };
        a.player = p;
        a.sampleRate = 0;
        Rec c = draw();
        assertEquals(1.0, a.viewPos, 0);                    // not divided by a zero rate
        assertEquals("1 taps  " + Marks.fmt(1.0), c.texts.get(0));
        assertSame(tv.markLine, c.linePaints.get(0));       // even the tap under the line is not selected

        a.sampleRate = Fixtures.SR;
        draw();
        assertEquals(3.0, a.viewPos, 1e-9);
        a.player = null;
        assertNotNull(a.markTimes);
    }
}
