"""Screen time -> story time.

A shot covers a story range [w0, w1]. Time skills set a rate r(w): how many story frames pass per screen frame
(1 = normal, 0.25 = 4x slow motion). Screen time is t(w) = integral of dw / r(w); we tabulate it on a fine grid and
invert it, so every screen frame gets an exact (fractional) story frame. Several time skills multiply their rates.
Freeze: a rate function may carry `holds` = [(story frame, screen frames)]: story time stops there for that many
screen frames (r = 0 for a while; the camera can still move if the shot uses camera_clock "screen").
"""
import bisect


class TimeMap:
    def __init__(self, w0, w1, rate_fns, step=0.01):
        self.w0, self.w1 = w0, w1
        ws, ts, t, w = [w0], [0.0], 0.0, w0
        holds = sorted((hw, n) for fn in rate_fns for hw, n in getattr(fn, "holds", []) if w0 <= hw <= w1 and n > 0)
        while holds and holds[0][0] <= w0:  # a freeze on the very first story frame
            t += holds.pop(0)[1]
            ws.append(w0)
            ts.append(t)
        while w < w1:
            dw = min(step, w1 - w)
            if holds and w + dw >= holds[0][0]:  # land exactly on the freeze point
                dw = holds[0][0] - w
            mid = w + dw / 2
            r = 1.0
            for fn in rate_fns:
                r *= fn(mid)
            t += dw / max(r, 1e-6)
            w += dw
            ws.append(w)
            ts.append(t)
            while holds and w >= holds[0][0]:  # story stands still while screen time runs on
                t += holds.pop(0)[1]
                ws.append(w)
                ts.append(t)
        self._ws, self._ts = ws, ts
        self.screen_frames = int(round(ts[-1]))

    def story_at(self, t):
        """Story frame at screen frame t (linear inside the fine grid)."""
        ts, ws = self._ts, self._ws
        if t <= 0:
            return ws[0]
        if t >= ts[-1]:
            return ws[-1]
        i = bisect.bisect_right(ts, t)
        t0, t1, w0, w1 = ts[i - 1], ts[i], ws[i - 1], ws[i]
        return w0 + (w1 - w0) * (t - t0) / (t1 - t0)

    def screen_at(self, w):
        """Screen frame at which story frame w is shown."""
        i = min(max(bisect.bisect_left(self._ws, w), 1), len(self._ws) - 1)
        w0, w1, t0, t1 = self._ws[i - 1], self._ws[i], self._ts[i - 1], self._ts[i]
        return t0 + (t1 - t0) * (w - w0) / max(w1 - w0, 1e-9)

    def frames(self):
        """(screen frame, story frame) for every output frame."""
        return [(t, self.story_at(t)) for t in range(self.screen_frames)]
