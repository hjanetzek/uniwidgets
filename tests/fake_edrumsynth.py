"""A fake eDrumSynth 0.3.x sequencer panel (0.3.2: the per-track lengths when its TTL has them) on a fake processor (testing.processor_from_ports from
the plugin's TTL): the panel ports' semantics (SEQUENCER_PLAN.md section 9) on one pattern,
enough to drive the SEQ page headless: settings and the selection act on change, the step
buttons on a rising edge (toggle and select), the selected step's fields on change, Euclid and
clear; Internal mode plays from seq_play; run(steps) is one plugin run that advances the
playheads by steps; the outputs are written to the engine's monitors."""

TRACKS = ["bd", "t1", "t2", "sd", "cy", "hhc", "hho"]
FIELDS = ["velocity", "note", "prob", "flam", "shift"]
LOCKS = ["lock1_target", "lock1_value", "lock2_target", "lock2_value"]


class FakeEDrumSynth:

    def __init__(self, processor):
        self.p = processor
        self.z = processor.controllers_dict
        self.mon = processor.engine.monitors
        self.steps = [[dict(on=False, velocity=127, note=60, prob=100, flam=0, shift=0, lock1_target=0,
                            lock1_value=0, lock2_target=0, lock2_value=0) for _ in range(64)] for _ in TRACKS]
        self.length = [16] * len(TRACKS)
        # 0.3.2's seq_out_len_<track> (False: as 0.3.1, only seq_out_track_length)
        self.per_track_lengths = "seq_out_len_bd" in self.mon
        self.pos = [-1] * len(TRACKS)
        self.flash = 0
        self.sel = 0
        self.running = False
        self.runs = 0
        self.seen = {s: z.value for s, z in self.z.items() if s.startswith("seq_")}
        self.write()

    def v(self, sym):
        return self.z[sym].value

    def changed(self, sym):
        v, old = self.v(sym), self.seen.get(sym)
        self.seen[sym] = v
        return v != old

    def triggered(self, sym):
        v, old = self.v(sym), self.seen.get(sym, 0)
        self.seen[sym] = v
        return v > 0.5 >= old

    def run(self, steps=0):
        self.runs += 1
        track, page = int(self.v("seq_track")), int(self.v("seq_page"))
        pc, sc = self.changed("seq_page"), self.changed("seq_step")
        if pc or sc:
            self.sel = page * 16 + int(self.v("seq_step"))
        for i in range(16):
            if self.triggered(f"seq_button{i + 1}"):
                self.sel = page * 16 + i
                st = self.steps[track][self.sel]
                st["on"] = not st["on"]
        for f in FIELDS + LOCKS:
            if self.changed(f"seq_step_{f}" if f in FIELDS else f"seq_{f}"):
                self.steps[track][self.sel][f] = int(self.v(f"seq_step_{f}" if f in FIELDS else f"seq_{f}"))
        if self.changed("seq_track_length"):
            self.length[track] = int(self.v("seq_track_length"))
        if self.triggered("seq_clear_track"):
            for st in self.steps[track]:
                st["on"] = False
        if self.triggered("seq_euclid"):
            n, k, rot = self.length[track], int(self.v("seq_euclid_fill")), int(self.v("seq_euclid_rotation"))
            for i in range(n):
                self.steps[track][(i + rot) % n]["on"] = (i * k) % n < k
        self.running = int(self.v("seq_mode")) == 2 and self.v("seq_play") >= 0.5
        self.flash = 0
        if self.running and steps:
            for t in range(len(TRACKS)):
                self.pos[t] = (self.pos[t] + steps) % self.length[t]
                if self.steps[t][self.pos[t]]["on"]:
                    self.flash |= 1 << t
        elif not self.running:
            self.pos = [-1] * len(TRACKS)
        self.write()

    def mask(self, t, page):
        return sum(1 << i for i in range(16) if self.steps[t][page * 16 + i]["on"])

    def write(self):
        m = self.mon
        track, page = int(self.v("seq_track")), int(self.v("seq_page"))
        m["seq_out_running"] = 1.0 if self.running else 0.0
        m["seq_out_flash"] = float(self.flash)
        m["seq_out_mutes"] = float(sum(1 << t for t, s in enumerate(TRACKS) if self.v(f"seq_mute_{s}") >= 0.5))
        m["seq_out_bpm"] = float(self.v("seq_tempo"))
        m["seq_out_selected"] = float(self.sel)
        m["seq_out_track_length"] = float(self.length[track])
        for t, s in enumerate(TRACKS):
            m[f"seq_out_pos_{s}"] = float(self.pos[t])
            m[f"seq_out_grid_{s}"] = float(self.mask(t, page))
            if self.per_track_lengths:
                m[f"seq_out_len_{s}"] = float(self.length[t])
        m["seq_out_mask"] = float(self.mask(track, page))
        for i in range(16):
            m[f"seq_out_vel{i + 1}"] = float(self.steps[track][page * 16 + i]["velocity"])
        st = self.steps[track][self.sel]
        m["seq_out_step_active"] = 1.0 if st["on"] else 0.0
        for f in FIELDS:
            m[f"seq_out_step_{f}"] = float(st[f])
        for f in LOCKS:
            m[f"seq_out_{f}"] = float(st[f])
