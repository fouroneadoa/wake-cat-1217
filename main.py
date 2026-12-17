#!/usr/bin/env python3
"""Squashed Mattress: a giant sleepy orange cat using a tiny alarm clock
as a heated mattress. Caption-free, no letters or numbers anywhere.
Pure stdlib rasterizer, supersampled 2x, deterministic."""
import math, os, random, struct, zlib

W = H = 1024
SS = 2
SW, SH = W * SS, H * SS
buf = bytearray(SW * SH * 3)
rng = random.Random(1217)

def S(v): return v * SS

def blend_px(x, y, c, a):
    if 0 <= x < SW and 0 <= y < SH:
        i = (y * SW + x) * 3
        if a >= 255:
            buf[i], buf[i+1], buf[i+2] = c
        else:
            ia = 255 - a
            buf[i]   = (c[0]*a + buf[i]*ia) // 255
            buf[i+1] = (c[1]*a + buf[i+1]*ia) // 255
            buf[i+2] = (c[2]*a + buf[i+2]*ia) // 255

def span(y, x0, x1, c, a=255):
    if y < 0 or y >= SH: return
    x0 = max(0, x0); x1 = min(SW-1, x1)
    if x1 < x0: return
    if a >= 255:
        row = bytes(c) * (x1 - x0 + 1)
        i = (y * SW + x0) * 3
        buf[i:i+len(row)] = row
    else:
        for x in range(x0, x1+1):
            blend_px(x, y, c, a)

def rect(x0, y0, x1, y1, c, a=255):
    for y in range(S(y0), S(y1)+1):
        span(y, S(x0), S(x1), c, a)

def vgrad(x0, y0, x1, y1, top, bot):
    for yy in range(y0, y1+1):
        t = (yy - y0) / max(1, y1 - y0)
        c = tuple(int(top[i] + (bot[i]-top[i])*t) for i in range(3))
        for y in range(S(yy), S(yy)+SS):
            span(y, S(x0), S(x1), c)

def ellipse(cx, cy, rx, ry, c, a=255, rot=0.0):
    # rotated ellipse via scanline quadratic
    cr, sr = math.cos(rot), math.sin(rot)
    ext = int(math.hypot(rx, ry)) + 2
    for yy in range(cy-ext, cy+ext+1):
        dy = yy - cy
        # solve for dx: ((dx*cr+dy*sr)/rx)^2 + ((-dx*sr+dy*cr)/ry)^2 = 1
        A = (cr/rx)**2 + (sr/ry)**2
        B = 2*dy*(cr*sr/rx**2 - sr*cr/ry**2)
        C = (dy*sr/rx)**2 + (dy*cr/ry)**2 - 1
        disc = B*B - 4*A*C
        if disc < 0: continue
        sq = math.sqrt(disc)
        dx0 = (-B - sq) / (2*A); dx1 = (-B + sq) / (2*A)
        for y in range(S(yy), S(yy)+SS):
            span(y, S(int(cx+dx0)), S(int(cx+dx1)), c, a)

def poly(pts, c, a=255):
    ys = [p[1] for p in pts]
    for yy in range(min(ys), max(ys)+1):
        xs = []
        n = len(pts)
        for i in range(n):
            x0, y0 = pts[i]; x1, y1 = pts[(i+1) % n]
            if (y0 <= yy < y1) or (y1 <= yy < y0):
                xs.append(x0 + (yy - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for k in range(0, len(xs)-1, 2):
            for y in range(S(yy), S(yy)+SS):
                span(y, S(int(xs[k])), S(int(xs[k+1])), c, a)

def blob(pts, c, a=255):
    """Smooth closed shape through control points (Catmull-Rom)."""
    out = []
    n = len(pts)
    for i in range(n):
        p0, p1, p2, p3 = pts[i-1], pts[i], pts[(i+1) % n], pts[(i+2) % n]
        for t_i in range(16):
            t = t_i / 16; t2, t3 = t*t, t*t*t
            x = 0.5*((2*p1[0]) + (-p0[0]+p2[0])*t + (2*p0[0]-5*p1[0]+4*p2[0]-p3[0])*t2 + (-p0[0]+3*p1[0]-3*p2[0]+p3[0])*t3)
            y = 0.5*((2*p1[1]) + (-p0[1]+p2[1])*t + (2*p0[1]-5*p1[1]+4*p2[1]-p3[1])*t2 + (-p0[1]+3*p1[1]-3*p2[1]+p3[1])*t3)
            out.append((int(x), int(y)))
    poly(out, c, a)
    return out

def disc(cx, cy, r, c, a=255):
    ellipse(cx, cy, r, r, c, a)

def line(p0, p1, w, c, a=255):
    x0, y0 = p0; x1, y1 = p1
    steps = max(1, int(math.hypot(x1-x0, y1-y0)))
    r = max(1, w // 2)
    for i in range(steps+1):
        t = i / steps
        disc(int(x0 + (x1-x0)*t), int(y0 + (y1-y0)*t), r, c, a)

def curve(pts, w, c, a=255):
    """Open Catmull-Rom stroke."""
    ext = [pts[0]] + list(pts) + [pts[-1]]
    prev = None
    for i in range(len(ext)-3):
        p0, p1, p2, p3 = ext[i], ext[i+1], ext[i+2], ext[i+3]
        for t_i in range(20):
            t = t_i / 20; t2, t3 = t*t, t*t*t
            x = 0.5*((2*p1[0]) + (-p0[0]+p2[0])*t + (2*p0[0]-5*p1[0]+4*p2[0]-p3[0])*t2 + (-p0[0]+3*p1[0]-3*p2[0]+p3[0])*t3)
            y = 0.5*((2*p1[1]) + (-p0[1]+p2[1])*t + (2*p0[1]-5*p1[1]+4*p2[1]-p3[1])*t2 + (-p0[1]+3*p1[1]-3*p2[1]+p3[1])*t3)
            cur = (int(x), int(y))
            if prev: line(prev, cur, w, c, a)
            prev = cur
    if prev: line(prev, pts[-1], w, c, a)

def arc(cx, cy, rx, ry, a0, a1, w, c, alpha=255):
    steps = max(8, int(abs(a1-a0) * max(rx, ry) / 4))
    prev = None
    for i in range(steps+1):
        t = a0 + (a1-a0) * i / steps
        cur = (int(cx + rx*math.cos(t)), int(cy + ry*math.sin(t)))
        if prev: line(prev, cur, w, c, alpha)
        prev = cur

# palette
INK    = (92, 48, 32)      # warm brown outline
WALL_T = (252, 214, 168)
WALL_B = (247, 183, 138)
FLOOR  = (176, 116, 72)
FLOOR_D= (146, 90, 54)
TEAL   = (38, 138, 140)
TEAL_D = (26, 104, 112)
TEAL_L = (86, 178, 172)
CREAM  = (255, 243, 214)
SKY_T  = (156, 210, 232)
SKY_B  = (255, 176, 118)
SUN    = (255, 236, 170)
CURTAIN= (196, 84, 66)
CAT    = (244, 150, 58)
CAT_L  = (252, 182, 96)
CAT_D  = (214, 108, 38)
CAT_XD = (186, 84, 30)
BELLY  = (255, 222, 178)
PINK   = (248, 150, 148)
RED    = (208, 52, 52)
RED_D  = (164, 34, 40)
GOLD   = (246, 190, 74)
GOLD_D = (206, 142, 40)
FACE   = (255, 250, 232)
BLUE   = (110, 190, 235)
WHITE  = (255, 255, 255)

def room():
    vgrad(0, 0, 1023, 780, WALL_T, WALL_B)
    # floor with planks
    vgrad(0, 780, 1023, 1023, FLOOR, FLOOR_D)
    for i, yy in enumerate(range(812, 1024, 44)):
        rect(0, yy, 1023, yy+3, (120, 72, 42), 160)
    for xx in range(-200, 1200, 190):
        line((xx, 1023), (xx+260, 780), 3, (120, 72, 42), 110)
    rect(0, 772, 1023, 782, (214, 150, 104))
    # arched window, back-left: morning sun
    blob([(64,540),(64,250),(124,110),(262,62),(400,110),(460,250),(460,540)], INK)
    blob([(82,528),(82,254),(140,128),(262,82),(384,128),(442,254),(442,528)], SKY_T)
    # sky glow bands + sun + distant hills
    ellipse(262, 470, 150, 90, SKY_B, 120)
    disc(300, 250, 74, SUN)
    disc(300, 250, 92, SUN, 70)
    blob([(82,528),(82,440),(200,392),(330,428),(442,398),(442,528)], (232, 132, 92), 200)
    blob([(82,528),(82,478),(220,438),(350,468),(442,452),(442,528)], (198, 102, 76), 210)
    # window cross bars
    rect(254, 96, 270, 528, INK)
    rect(82, 318, 442, 334, INK)
    # curtains (rust), tied back
    blob([(64,120),(128,94),(142,300),(116,470),(92,540),(62,470),(58,260)], CURTAIN)
    blob([(460,120),(396,94),(382,300),(408,470),(432,540),(462,470),(466,260)], CURTAIN)
    for k in range(4):
        curve([(112+k*16,140),(128+k*14,320),(118+k*12,500)], 5, (164,62,50), 170)
        curve([(412-k*16,140),(396-k*14,320),(406-k*12,500)], 5, (164,62,50), 170)
    ellipse(104, 452, 28, 14, GOLD_D, 255, 0.5)
    ellipse(420, 452, 28, 14, GOLD_D, 255, 0.5)
    line((44, 104), (480, 104), 12, INK)
    disc(40, 104, 14, GOLD_D); disc(484, 104, 14, GOLD_D)
    for k in range(7):
        ellipse(96+k*56, 128, 34, 30, CURTAIN)
    # sun rays raking across the room (one light source, from window)
    poly([(300,180),(980,560),(980,700),(360,420)], (255, 226, 150), 52)
    poly([(200,420),(860,820),(700,900),(160,560)], (255, 226, 150), 40)
    # small wall picture: a fish silhouette (no text), back-right
    rect(790, 120, 950, 268, INK)
    rect(802, 132, 938, 256, (250, 230, 196))
    blob([(828,194),(872,162),(916,194),(872,226)], TEAL)
    poly([(916,194),(940,172),(940,216)], TEAL_D)
    disc(850, 188, 6, WHITE)
    # rug: big teal oval, foreground, opposite the orange cat
    ellipse(512, 856, 478, 152, TEAL_D)
    ellipse(512, 848, 462, 142, TEAL)
    ellipse(512, 848, 392, 112, TEAL_L, 120)
    ellipse(512, 848, 330, 92, TEAL)
    for k in range(26):  # rug fringe ticks
        ang = math.pi * (0.08 + 0.84 * k / 25)
        x = int(512 + 478*math.cos(ang)); y = int(856 + 152*math.sin(ang))
        line((x, y), (x + int(16*math.cos(ang)), y + int(10*math.sin(ang))), 5, TEAL_L, 200)

def ground_shadow():
    ellipse(580, 892, 440, 88, (90, 44, 40), 66)
    ellipse(580, 886, 396, 74, (90, 44, 40), 46)

def clock_under():
    """Tiny alarm clock, drawn before the cat so the belly squashes it."""
    cx, cy = 648, 840
    # kicking legs (drawn first, splayed in panic)
    line((cx-84, cy+78), (cx-150, cy+132), 17, INK)
    line((cx+84, cy+78), (cx+158, cy+120), 17, INK)
    ellipse(cx-162, cy+138, 30, 15, RED_D, 255, -0.4)
    ellipse(cx+170, cy+124, 30, 15, RED_D, 255, 0.5)
    # bent bells, squashed flat on top
    ellipse(cx-172, cy-82, 64, 34, GOLD_D, 255, -0.6)
    ellipse(cx-172, cy-86, 56, 27, GOLD, 255, -0.6)
    ellipse(cx+172, cy-82, 64, 34, GOLD_D, 255, 0.6)
    ellipse(cx+172, cy-86, 56, 27, GOLD, 255, 0.6)
    line((cx-80, cy-76), (cx-134, cy-100), 13, INK)
    line((cx+80, cy-76), (cx+134, cy-100), 13, INK)
    # hammer between bells, mid-rattle
    line((cx, cy-78), (cx+34, cy-128), 11, INK)
    disc(cx+40, cy-134, 17, RED)
    # squashed body: wide, short ellipse (the mattress spring)
    ellipse(cx, cy, 172, 130, RED_D)
    ellipse(cx, cy-6, 164, 122, RED)
    ellipse(cx, cy-2, 142, 104, FACE)
    ellipse(cx, cy-2, 142, 104, (255, 226, 190), 90)
    # tick marks only -- no numerals, ever
    for k in range(12):
        ang = k * math.pi / 6
        r0, r1 = (118, 132) if k % 3 == 0 else (124, 132)
        line((int(cx + r0*math.cos(ang)), int(cy-2 + r0*0.74*math.sin(ang))),
             (int(cx + r1*math.cos(ang)), int(cy-2 + r1*0.74*math.sin(ang))),
             7 if k % 3 == 0 else 4, INK)
    # drooping hands, melted with effort
    curve([(cx, cy-2), (cx-38, cy-38), (cx-66, cy-30)], 10, INK)
    curve([(cx, cy-2), (cx+30, cy+34), (cx+58, cy+62)], 8, RED_D)
    disc(cx, cy-2, 11, INK)

def cat():
    # tail first: curls around the clock on the right
    curve([(880,640),(962,740),(950,866),(852,930),(758,916)], 62, CAT_D)
    curve([(880,640),(962,740),(950,866),(852,930),(758,916)], 46, CAT)
    for (tx, ty) in [(936,780),(920,852),(856,898)]:
        line((tx-26, ty-16), (tx+22, ty+20), 15, CAT_XD, 220)
    ellipse(758, 916, 40, 28, CAT_L, 255, 0.4)
    # giant body blob: ~80% of frame width, sprawled
    body = [(210,470),(300,330),(520,262),(760,286),(912,420),(930,620),
            (850,706),(650,742),(420,736),(248,680),(182,580)]
    blob([(x, y+10) for x, y in body], CAT_XD)          # warm outline offset
    blob(body, CAT)
    # lit top / shaded belly for roundness
    ellipse(560, 420, 330, 150, CAT_L, 110, -0.06)
    ellipse(560, 672, 340, 96, CAT_D, 90)
    # cream belly patch sagging over the clock
    ellipse(622, 676, 196, 88, BELLY, 150, -0.03)
    ellipse(622, 700, 160, 56, (255, 236, 204), 120)
    # breathing curve lines on the belly
    arc(620, 646, 150, 56, 0.35, math.pi-0.35, 5, CAT_D, 70)
    arc(620, 678, 180, 66, 0.4, math.pi-0.4, 5, CAT_D, 50)
    # back stripes following the spine
    for (sx, sy, ln) in [(420,318,86),(540,292,96),(660,300,96),(772,342,88),(852,420,76)]:
        curve([(sx, sy), (sx+16, sy+ln//2), (sx+4, sy+ln)], 21, CAT_D, 235)
    for (sx, sy) in [(486,352),(606,332),(720,356)]:
        curve([(sx, sy), (sx+12, sy+34), (sx+2, sy+64)], 14, CAT_XD, 200)
    # hind leg + big paw, bottom right
    blob([(786,612),(900,640),(928,742),(862,806),(778,762),(758,676)], CAT)
    ellipse(864, 772, 66, 38, CAT_L, 255, -0.25)
    for k in range(3):
        arc(826+k*38, 756, 16, 19, -0.4, 2.2, 6, CAT_XD, 220)
    ellipse(864, 784, 24, 15, PINK, 200)
    # head: huge, resting left, blissful
    # flopped ears
    blob([(196,392),(150,268),(252,300),(292,392)], CAT_D)
    blob([(206,372),(178,296),(246,322),(268,380)], PINK)
    blob([(404,330),(478,238),(512,356),(452,420)], CAT_D)
    blob([(420,340),(466,282),(486,356),(448,398)], PINK)
    ellipse(332, 486, 216, 188, CAT_XD)
    ellipse(332, 478, 208, 180, CAT)
    ellipse(300, 420, 150, 104, CAT_L, 120, -0.2)
    # forehead stripes
    for dx in (-52, 0, 52):
        curve([(332+dx, 322), (332+dx+8, 362), (332+dx, 396)], 15, CAT_D, 230)
    # muzzle + cheeks
    ellipse(332, 566, 128, 82, BELLY)
    ellipse(226, 548, 52, 34, PINK, 170)
    ellipse(438, 548, 52, 34, PINK, 170)
    # closed blissful eyes: deep happy arcs
    arc(252, 486, 46, 34, 0.15*math.pi, 0.85*math.pi, 13, INK)
    arc(412, 486, 46, 34, 0.15*math.pi, 0.85*math.pi, 13, INK)
    # nose + tiny open mouth + tongue lolling out
    blob([(308,540),(356,540),(332,570)], (232, 96, 110))
    arc(306, 574, 27, 20, 0.1*math.pi, 0.95*math.pi, 8, INK)
    arc(360, 574, 27, 20, 0.05*math.pi, 0.9*math.pi, 8, INK)
    blob([(336,592),(372,592),(374,640),(354,660),(338,636)], (246, 128, 140))
    line((356, 600), (356, 640), 5, (214, 92, 108), 200)
    # drool bubble at mouth corner
    disc(300, 612, 17, BLUE, 120)
    disc(294, 605, 6, WHITE, 200)
    # whiskers, relaxed and drooping
    for (y0, y1) in [(548, 566), (572, 606), (596, 646)]:
        curve([(238, y0), (168, y0+8), (108, y1)], 5, (255, 240, 220), 220)
        curve([(426, y0), (496, y0+8), (556, y1)], 5, (255, 240, 220), 220)
    # front paw tucked under chin
    ellipse(300, 688, 118, 52, CAT, 255, 0.12)
    ellipse(300, 700, 104, 40, CAT_L, 160, 0.12)
    for k in range(3):
        arc(238+k*56, 690, 20, 22, -0.3, 2.4, 6, CAT_XD, 220)
    # draped paw hanging over the clock face (drawn after clock features
    # would hide them; here it lands on the clock's left edge)
    curve([(486,596),(500,682),(534,762)], 92, CAT)
    curve([(486,596),(500,682),(534,762)], 74, CAT_L)
    line((472, 648), (528, 636), 13, CAT_D, 200)
    line((482, 706), (538, 696), 13, CAT_D, 200)
    ellipse(536, 782, 52, 44, CAT_L, 255, 0.3)
    for k in range(3):
        arc(506+k*32, 798, 14, 17, 0.2, 2.8, 6, CAT_XD, 230)

def clock_face_and_arms():
    cx, cy = 648, 840
    # dizzy spiral eyes (visible below the belly line)
    for ex in (cx-52, cx+52):
        for r in (22, 14, 7):
            arc(ex, cy+6, r, r*0.82, 0.4, 0.4+math.pi*1.7, 6, INK)
        disc(ex, cy+6, 4, INK)
    # raised desperate brows
    curve([(cx-80, cy-34), (cx-52, cy-48), (cx-26, cy-36)], 8, INK)
    curve([(cx+26, cy-36), (cx+52, cy-48), (cx+80, cy-34)], 8, INK)
    # puffed cheeks + wide screaming mouth (silent)
    ellipse(cx-88, cy+44, 30, 24, PINK, 190)
    ellipse(cx+88, cy+44, 30, 24, PINK, 190)
    ellipse(cx, cy+56, 44, 38, (120, 30, 36))
    ellipse(cx, cy+74, 26, 16, (226, 96, 104))
    arc(cx, cy+56, 44, 38, 0, 2*math.pi, 6, INK)
    # crack across the face from the weight
    curve([(cx+96, cy-58), (cx+72, cy-18), (cx+92, cy+22), (cx+70, cy+58)], 5, INK, 200)
    curve([(cx+72, cy-18), (cx+40, cy-6)], 4, INK, 170)
    # sweat drops flying off
    for (sx, sy, s) in [(cx-168, cy-30, 17), (cx+172, cy-52, 20), (cx+196, cy+30, 15), (cx-196, cy+44, 14)]:
        blob([(sx, sy-s), (sx+s*0.72, sy+s*0.5), (sx, sy+s), (sx-s*0.72, sy+s*0.5)], BLUE)
        disc(sx-4, sy+2, max(3, s//4), WHITE, 220)
    # rattle / motion lines around the clock
    for (x0, y0, x1, y1) in [(cx-206, cy-96, cx-168, cy-70), (cx-222, cy-10, cx-182, cy-6),
                             (cx+206, cy-110, cx+168, cy-82), (cx+226, cy-24, cx+186, cy-18),
                             (cx-190, cy+96, cx-152, cy+80), (cx+196, cy+104, cx+158, cy+86)]:
        line((x0, y0), (x1, y1), 9, INK, 190)
    # thin arm up on the right waving a white flag of surrender
    curve([(cx+152, cy+6), (cx+224, cy-70), (cx+242, cy-158)], 15, INK)
    disc(cx+242, cy-158, 14, RED)
    line((cx+242, cy-158), (cx+242, cy-292), 8, INK)
    # waving flag: sharp polygon with a swallow notch, ink outline
    flag = [(cx+242, cy-292), (cx+306, cy-276), (cx+348, cy-288), (cx+318, cy-250),
            (cx+348, cy-214), (cx+300, cy-224), (cx+242, cy-232)]
    poly(flag, INK)
    poly([(x, y+5) for x, y in flag], WHITE)
    curve([(cx+250, cy-262), (cx+296, cy-250), (cx+330, cy-254)], 5, (196, 204, 220), 200)
    # other arm weakly tapping its own cracked bell
    curve([(cx-152, cy+12), (cx-224, cy-44), (cx-212, cy-116)], 15, INK)
    disc(cx-212, cy-120, 14, RED)
    for k in range(3):
        arc(cx-212, cy-120, 26+k*16, 22+k*13, -2.4, -0.7, 5, GOLD_D, 200)

def props():
    # sole prop: spilled coffee cup, front-left (tried everything)
    ellipse(168, 926, 96, 26, (96, 54, 34), 200)          # puddle
    ellipse(140, 918, 60, 18, (122, 72, 42), 220)
    blob([(196,884),(268,862),(292,902),(232,934),(196,920)], TEAL_D)
    blob([(204,888),(262,870),(280,900),(232,924),(204,914)], TEAL)
    ellipse(276, 884, 17, 26, (96, 54, 34), 255, 0.7)     # coffee mouth
    arc(214, 946, 30, 14, 0.2, 2.6, 9, TEAL_D)            # handle
def texture():
    # hand-drawn fur strokes, seeded, following the body's fall
    for _ in range(170):
        x = rng.randint(220, 900); y = rng.randint(330, 740)
        # keep strokes roughly inside the body ellipse
        if ((x-560)/360)**2 + ((y-540)/250)**2 > 0.92: continue
        ln = rng.randint(14, 34)
        ang = rng.uniform(0.9, 1.7)
        c = CAT_D if rng.random() < 0.6 else CAT_L
        line((x, y), (int(x+ln*math.cos(ang)), int(y+ln*math.sin(ang))), 4, c, 42)
    for _ in range(55):  # head fur
        x = rng.randint(170, 500); y = rng.randint(330, 620)
        if ((x-332)/200)**2 + ((y-478)/172)**2 > 0.9: continue
        ln = rng.randint(10, 24); ang = rng.uniform(1.0, 1.9)
        line((x, y), (int(x+ln*math.cos(ang)), int(y+ln*math.sin(ang))), 4, CAT_D, 34)
    # paper grain over everything
    for _ in range(9000):
        x = rng.randrange(SW); y = rng.randrange(SH)
        v = rng.choice((0, 255))
        blend_px(x, y, (v, v, v), 10)
    # warm vignette corners
    for (vx, vy) in [(0,0),(1023,0),(0,1023),(1023,1023)]:
        ellipse(vx, vy, 420, 420, (120, 56, 36), 15)

def downsample():
    out = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            i0 = ((2*y)*SW + 2*x) * 3
            i1 = i0 + SW*3
            o = (y*W + x) * 3
            for ch in range(3):
                out[o+ch] = (buf[i0+ch] + buf[i0+3+ch] + buf[i1+ch] + buf[i1+3+ch] + 2) // 4
    return bytes(out)

def write_png(path, raw):
    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    scan = b"".join(b"\x00" + raw[y*W*3:(y+1)*W*3] for y in range(H))
    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(scan, 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)

def main():
    room()
    ground_shadow()
    clock_under()
    cat()
    clock_face_and_arms()
    props()
    texture()
    out_dir = (os.environ.get("MAKEFUN_OUTPUT_DIR")
               or os.environ.get("OUT_DIR") or "/output")
    os.makedirs(out_dir, exist_ok=True)
    write_png(os.path.join(out_dir, "entry.png"), downsample())

if __name__ == "__main__":
    main()
