"""The position of a playback stream that is audible right now (used by the tap window, tools/tap_marker.py).

The audio callback logs, for every block, the DAC time at which the block leaves the sound card, the sample position
it starts at, the playback speed and its length. A tap takes the position being heard at the stream time of the key
press, not the position the callback has reached (a buffer ahead of what is audible).

A calibrated tap delay that is negative (the user taps early) asks for a position slightly in the future, possibly
past the latest logged block: a tap therefore extrapolates with that block's speed (`extrapolate=True`), while the
displayed and the stop position stay clamped to what has really been played.
"""


def heard_position(pos, speed, history, sr, stream_time, latency, active, extrapolate=False):
    """Playback position (samples) that is audible at `stream_time` (s).

    pos: the position the callback has reached; history: [(dac_time, start sample, speed, frames), ...] of the
    latest callbacks; latency: the stream's output latency (s), used when the host API reports no DAC times;
    active: whether the stream is running (otherwise `pos` is returned); extrapolate: a stream time after the end of
    the latest block continues at its speed instead of stopping at its end."""
    if not active:
        return pos
    entries = [h for h in history if h[0] > 0]
    if entries:
        past = [h for h in entries if h[0] <= stream_time]
        if not past:
            return entries[0][1]
        dac, start, block_speed, frames = past[-1]
        ahead = (stream_time - dac) * sr
        return start + (ahead if extrapolate else min(ahead, frames)) * block_speed
    return max(pos - latency * sr * speed, 0.0)
