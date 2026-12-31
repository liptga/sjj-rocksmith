package hu.sjj.tapmarker;

import java.io.File;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The list of taps (seconds, ascending) without any Android state: text format, file read / write, edits, jumps. */
final class Marks {
    static final Pattern MARK_RE = Pattern.compile("\\((\\d+\\.\\d+) s\\)");

    private Marks() {
    }

    static String fmt(double seconds) {
        long ms = Math.round(seconds * 1000);
        return String.format(Locale.US, "%02d:%02d.%03d", ms / 60000, (ms % 60000) / 1000, ms % 1000);
    }

    /** The line of tap `i` of the list in the tap file. */
    static String markText(List<Double> times, int i) {
        double t = times.get(i);
        return String.format(Locale.US, "%3d  %s  (%.3f s)", i + 1, fmt(t), t);
    }

    /** Reads the tap file into `times` (cleared first); the times end up ascending. A missing file leaves it empty. */
    static void load(File f, List<Double> times) throws IOException {
        times.clear();
        if (!f.exists()) {
            return;
        }
        try {
            for (String line : Files.readAllLines(f.toPath(), StandardCharsets.UTF_8)) {
                Matcher m = MARK_RE.matcher(line);
                if (m.find()) {
                    times.add(Double.parseDouble(m.group(1)));
                }
            }
            Collections.sort(times);
        } catch (RuntimeException e) {
            throw new IOException(e.getMessage(), e);
        }
    }

    /** Writes the tap file; deletes it when no tap is left. */
    static void save(File f, List<Double> times) throws IOException {
        if (times.isEmpty()) {
            Files.deleteIfExists(f.toPath());
            return;
        }
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < times.size(); i++) {
            sb.append(markText(times, i)).append('\n');
        }
        Files.write(f.toPath(), sb.toString().getBytes(StandardCharsets.UTF_8));
    }

    /**
     * Inserts the tap `t` keeping the list ascending; false (nothing inserted) when it lies within 20 ms of an
     * existing tap: a double tap, not a new one.
     */
    static boolean insert(List<Double> times, double t) {
        int at = Collections.binarySearch(times, t);
        at = at < 0 ? -at - 1 : at;
        if ((at > 0 && t <= times.get(at - 1) + 0.02) || (at < times.size() && t >= times.get(at) - 0.02)) {
            return false;
        }
        times.add(at, t);
        return true;
    }

    /** The tap nearest to `pos` (within half a second), or -1. */
    static int selected(List<Double> times, double pos) {
        int best = -1;
        double bestD = 0.5;
        for (int i = 0; i < times.size(); i++) {
            double d = Math.abs(times.get(i) - pos);
            if (d < bestD) {
                best = i;
                bestD = d;
            }
        }
        return best;
    }

    /**
     * {first, last} index of the scope (0 = the tap, 1 = from it to the end, 2 = all) around the selected tap `sel`,
     * or an empty array when there is none (no taps, or no selected tap for scope 0 / 1).
     */
    static int[] range(List<Double> times, int sel, int scope) {
        if (times.isEmpty()) {
            return new int[0];
        }
        if (scope == 2) {
            return new int[]{0, times.size() - 1};
        }
        if (sel < 0) {
            return new int[0];
        }
        return new int[]{sel, scope == 0 ? sel : times.size() - 1};
    }

    /** Moves the taps r[0]..r[1] by `ms` (never past the neighbouring tap or `duration`); returns the shift in s. */
    static double shift(List<Double> times, int[] r, int ms, double duration) {
        double lo = r[0] > 0 ? times.get(r[0] - 1) + 0.001 : 0;
        double hi = r[1] < times.size() - 1 ? times.get(r[1] + 1) - 0.001 : duration;
        double dt = Math.max(lo - times.get(r[0]), Math.min(hi - times.get(r[1]), ms / 1000.0));
        for (int i = r[0]; i <= r[1]; i++) {
            times.set(i, times.get(i) + dt);
        }
        return dt;
    }

    /** The previous (dir < 0) or next tap relative to `pos`, or -1 when there is none. */
    static double jumpTarget(List<Double> times, double pos, int dir) {
        double target = -1;
        for (double t : times) {
            if (dir > 0 && t > pos + 0.001) {
                target = t;
                break;
            }
            if (dir < 0 && t < pos - 0.001) {
                target = t;
            }
        }
        return target;
    }
}
