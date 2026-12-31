package hu.sjj.tapmarker;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.view.MotionEvent;
import android.view.View;

import java.util.List;

/**
 * Full-screen tap surface: the spectrogram scrolls right to left under a green "now" line at one third of
 * the width (what is audible right now is on the line), earlier taps are thin white lines, the last three
 * taps are listed at the bottom. While playing any finger-down is a tap; while stopped dragging scrolls the
 * song and the tap under the line (yellow) is the one the edit buttons act on.
 */
public class TapView extends View {
    /** What the view reads from the activity. */
    interface Host {
        Player player();

        CalibrationFlow cal();

        double viewPos();

        void setViewPos(double pos);

        List<Double> markTimes();

        Spectrogram.Spec spec();

        int sampleRate();

        double duration();

        int dp(int v);

        int panelHeight();

        int selectedMark();

        String markText(int i);

        void mark(long eventUptime);
    }

    final Host host;
    static final float VISIBLE_SEC = 6f;
    final Paint paint = new Paint();
    final Paint nowLine = new Paint();
    final Paint markLine = new Paint();
    final Paint selLine = new Paint();
    final Paint label = new Paint();
    final Rect src = new Rect();
    final Rect dst = new Rect();
    Bitmap bmp;
    int[] px;
    int bw;                                     // width of bmp, 0 while bmp is null

    TapView(Context c, Host host) {
        super(c);
        this.host = host;
        paint.setFilterBitmap(true);
        nowLine.setColor(Color.rgb(0, 255, 0));
        nowLine.setStrokeWidth(host.dp(2));
        markLine.setColor(Color.argb(150, 255, 255, 255));
        markLine.setStrokeWidth(2);
        selLine.setColor(Color.YELLOW);
        selLine.setStrokeWidth(host.dp(3));
        label.setColor(Color.WHITE);
        label.setTypeface(Typeface.MONOSPACE);
        label.setTextSize(host.dp(18));
        label.setAntiAlias(true);
    }

    float lastX;

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        int a = e.getActionMasked();
        if (host.player() != null) {
            if (a == MotionEvent.ACTION_DOWN || a == MotionEvent.ACTION_POINTER_DOWN) {
                host.mark(e.getEventTime());
            }
        } else if (host.cal() != null) {
            if (a == MotionEvent.ACTION_DOWN) {
                host.cal().start();                // a stopped calibration piece starts; it is not dragged
            }
        } else if (a == MotionEvent.ACTION_DOWN) {
            lastX = e.getX();
        } else if (a == MotionEvent.ACTION_MOVE && getWidth() > 0) {
            host.setViewPos(Math.max(0,
                    Math.min(host.duration(), host.viewPos() - (e.getX() - lastX) / (getWidth() / VISIBLE_SEC))));
            lastX = e.getX();
        }
        return true;
    }

    @Override
    protected void onDraw(Canvas c) {
        int w = getWidth();
        int h = getHeight();
        c.drawColor(Color.BLACK);
        Player p = host.player();
        int sampleRate = host.sampleRate();
        if (p != null && p.running && sampleRate > 0) {
            host.setViewPos(p.heard(System.nanoTime()) / sampleRate);
        }
        float lineX = w / 3f;
        float pxPerSec = w / VISIBLE_SEC;
        Spectrogram.Spec sp = host.spec();
        if (sp != null && sp.frames > 0) {
            drawSpectrogram(c, sp, w, h, lineX, pxPerSec);
        }
        int sel = p == null ? host.selectedMark() : -1;
        drawMarkLines(c, w, h, lineX, pxPerSec, sel);
        c.drawLine(lineX, 0, lineX, h, nowLine);
        drawTapList(c, w, h, sel);
        postInvalidateOnAnimation();
    }

    private void drawSpectrogram(Canvas c, Spectrogram.Spec sp, int w, int h, float lineX, float pxPerSec) {
        int newBw = Math.max(1, w / 2);
        if (bw != newBw) {                      // bw starts at 0 and newBw >= 1: the first draw allocates
            bw = newBw;
            bmp = Bitmap.createBitmap(bw, Spectrogram.ROWS, Bitmap.Config.ARGB_8888);
            px = new int[bw * Spectrogram.ROWS];
        }
        for (int x = 0; x < bw; x++) {
            double t = host.viewPos() + ((x + 0.5) * w / bw - lineX) / pxPerSec;
            fillColumn(sp, x, (int) Math.round((t - sp.offsetSec) / sp.hopSec));
        }
        bmp.setPixels(px, 0, bw, 0, 0, bw, Spectrogram.ROWS);
        src.set(0, 0, bw, Spectrogram.ROWS);
        dst.set(0, 0, w, h);
        c.drawBitmap(bmp, src, dst, paint);
    }

    private void fillColumn(Spectrogram.Spec sp, int x, int f) {
        if (f < 0 || f >= sp.frames) {
            for (int r = 0; r < Spectrogram.ROWS; r++) {
                px[r * bw + x] = 0xFF000000;
            }
            return;
        }
        int o = f * Spectrogram.ROWS;
        for (int r = 0; r < Spectrogram.ROWS; r++) {
            px[(Spectrogram.ROWS - 1 - r) * bw + x] = Spectrogram.PAL[sp.data[o + r] & 0xff];
        }
    }

    private void drawMarkLines(Canvas c, int w, int h, float lineX, float pxPerSec, int sel) {
        List<Double> markTimes = host.markTimes();
        for (int i = 0; i < markTimes.size(); i++) {
            float x = lineX + (float) ((markTimes.get(i) - host.viewPos()) * pxPerSec);
            if (x >= 0 && x <= w) {
                c.drawLine(x, 0, x, h, i == sel ? selLine : markLine);
            }
        }
    }

    private void drawTapList(Canvas c, int w, int h, int sel) {
        List<Double> markTimes = host.markTimes();
        int from = Math.max(0, markTimes.size() - 3);
        float lh = label.getTextSize() * 1.3f;
        float top = h - host.panelHeight() - lh * 4.2f;
        paint.setColor(Color.argb(170, 0, 0, 0));
        c.drawRect(0, top, w, h - host.panelHeight(), paint);
        c.drawText(markTimes.size() + " taps  " + Marks.fmt(host.viewPos()) + (sel >= 0 ? "  ▶ #" + (sel + 1) : ""), host.dp(10),
                top + lh, label);
        for (int i = from; i < markTimes.size(); i++) {
            c.drawText(host.markText(i).trim(), host.dp(10), top + lh * (2 + i - from), label);
        }
    }
}
