import os, sys, math, zlib, struct

S = 2
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)

def clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)

def mix(a, b, t):
    return tuple(clamp(a[i] + (b[i] - a[i]) * t) for i in range(3))

def put(x, y, c, alpha=1.0):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        if alpha >= 1.0:
            buf[i], buf[i+1], buf[i+2] = c
        else:
            buf[i] = clamp(buf[i] * (1-alpha) + c[0] * alpha)
            buf[i+1] = clamp(buf[i+1] * (1-alpha) + c[1] * alpha)
            buf[i+2] = clamp(buf[i+2] * (1-alpha) + c[2] * alpha)

CLIP = None

def span(y, x0, x1, c, alpha=1.0):
    if y < 0 or y >= H:
        return
    if CLIP is not None:
        ccx, ccy, crad = CLIP
        dy = y - ccy
        if abs(dy) > crad:
            return
        half = math.sqrt(crad*crad - dy*dy)
        x0 = max(x0, int(ccx-half)); x1 = min(x1, int(ccx+half))
    x0 = max(0, x0); x1 = min(W-1, x1)
    if x1 < x0:
        return
    i = (y*W + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 1.0:
        buf[i:i+n*3] = bytes(c) * n
    else:
        for x in range(x0, x1+1):
            put(x, y, c, alpha)

def rect(x0, y0, x1, y1, c, alpha=1.0):
    x0, y0, x1, y1 = int(x0*S), int(y0*S), int(x1*S), int(y1*S)
    for y in range(max(0,y0), min(H,y1)):
        span(y, x0, x1-1, c, alpha)

def ellipse(cx, cy, rx, ry, c, alpha=1.0, rot=0.0):
    cx, cy, rx, ry = cx*S, cy*S, rx*S, ry*S
    if rot == 0.0:
        for y in range(int(cy-ry), int(cy+ry)+1):
            t = (y-cy)/ry
            if abs(t) <= 1.0:
                half = rx * math.sqrt(1-t*t)
                span(y, int(cx-half), int(cx+half), c, alpha)
        return
    cr, sr = math.cos(rot), math.sin(rot)
    R = max(rx, ry) + 2
    for y in range(int(cy-R), int(cy+R)+1):
        lo = None
        for x in range(int(cx-R), int(cx+R)+1):
            dx, dy = x-cx, y-cy
            u = dx*cr + dy*sr
            v = -dx*sr + dy*cr
            inside = (u/rx)**2 + (v/ry)**2 <= 1.0
            if inside and lo is None:
                lo = x
            if not inside and lo is not None:
                span(y, lo, x-1, c, alpha); lo = None
        if lo is not None:
            span(y, lo, int(cx+R), c, alpha)

def ring(cx, cy, r, width, c, alpha=1.0):
    cx, cy, r, width = cx*S, cy*S, r*S, width*S
    ro, ri = r + width/2, max(0.0, r - width/2)
    for y in range(int(cy-ro), int(cy+ro)+1):
        dy = y - cy
        if abs(dy) > ro:
            continue
        outer = math.sqrt(ro*ro - dy*dy)
        if abs(dy) < ri:
            inner = math.sqrt(ri*ri - dy*dy)
            span(y, int(cx-outer), int(cx-inner), c, alpha)
            span(y, int(cx+inner), int(cx+outer), c, alpha)
        else:
            span(y, int(cx-outer), int(cx+outer), c, alpha)

def poly(pts, c, alpha=1.0):
    pts = [(x*S, y*S) for x, y in pts]
    ys = [p[1] for p in pts]
    for y in range(int(min(ys)), int(max(ys))+1):
        nodes = []
        n = len(pts)
        for i in range(n):
            x1, y1 = pts[i]; x2, y2 = pts[(i+1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                nodes.append(x1 + (y-y1) * (x2-x1) / (y2-y1))
        nodes.sort()
        for i in range(0, len(nodes)-1, 2):
            span(y, int(nodes[i]), int(nodes[i+1]), c, alpha)

def line(x1, y1, x2, y2, width, c, alpha=1.0):
    steps = max(2, int(math.hypot(x2-x1, y2-y1) * S))
    for i in range(steps+1):
        t = i/steps
        ellipse(x1+(x2-x1)*t, y1+(y2-y1)*t, width/2, width/2, c, alpha)

def bezier(p0, p1, p2, p3, width, c, alpha=1.0):
    prev = p0
    for i in range(1, 121):
        t = i/120
        x = (1-t)**3*p0[0] + 3*(1-t)**2*t*p1[0] + 3*(1-t)*t*t*p2[0] + t**3*p3[0]
        y = (1-t)**3*p0[1] + 3*(1-t)**2*t*p1[1] + 3*(1-t)*t*t*p2[1] + t**3*p3[1]
        line(prev[0], prev[1], x, y, width, c, alpha)
        prev = (x, y)

def heart(cx, cy, size, c, alpha=1.0):
    ellipse(cx-size*0.32, cy-size*0.18, size*0.36, size*0.36, c, alpha)
    ellipse(cx+size*0.32, cy-size*0.18, size*0.36, size*0.36, c, alpha)
    poly([(cx-size*0.62, cy-size*0.05), (cx+size*0.62, cy-size*0.05), (cx, cy+size*0.75)], c, alpha)

# cabin background, warm gradient with panel glow
for y in range(H):
    t = y / H
    c = mix((24, 38, 78), (94, 52, 92), t)
    buf[y*W*3:(y+1)*W*3] = bytes(c) * W
ellipse(735, 300, 430, 380, (70, 110, 150), 0.20)
ellipse(735, 300, 300, 260, (90, 140, 180), 0.18)
for x in range(0, 1024, 128):
    rect(x, 0, x+3, 1024, (255,255,255), 0.06)
for y in range(0, 1024, 128):
    rect(0, y, 1024, y+3, (255,255,255), 0.05)
# rivets and cabin lights
for x in range(64, 1024, 128):
    for y in (42, 982):
        ellipse(x, y, 7, 7, (190,205,225), 0.8)
        ellipse(x-2, y-2, 2.5, 2.5, (255,255,255), 0.9)
for i, x in enumerate(range(90, 960, 145)):
    ellipse(x, 66, 26, 10, (255, 196, 92), 0.28)
    ellipse(x, 66, 15, 5, (255, 224, 150), 0.95)

# big round window with Earth
ellipse(705, 330, 305, 305, (16, 28, 58))
# stars deterministic
seed = 12345
for _ in range(170):
    seed = (seed * 1103515245 + 12345) % (2**31)
    x = 430 + seed % 560
    seed = (seed * 1103515245 + 12345) % (2**31)
    y = 45 + seed % 570
    if math.hypot(x-705, y-330) < 282:
        r = 1.5 + (seed % 3)
        ellipse(x, y, r, r, (255,255,240), 0.9)
# Earth crescent filling lower window, clipped inside the glass
CLIP = (705*S, 330*S, 282*S)
ellipse(745, 565, 285, 285, (35, 118, 205))
ellipse(745, 565, 285, 285, (90, 190, 240), 0.25)
for cx, cy, rx, ry, rot in [(610,470,95,42,-0.4),(760,520,120,55,0.3),(875,455,75,38,-0.2),(680,610,130,48,0.15),(855,625,95,42,-0.35)]:
    ellipse(cx, cy, rx, ry, (72, 190, 120), 0.95, rot)
    ellipse(cx-12, cy-8, rx*0.55, ry*0.55, (120, 215, 140), 0.8, rot)
for cx, cy, rx, ry in [(585,535,105,20),(730,455,130,22),(880,560,110,20),(665,675,150,24),(820,700,120,20)]:
    ellipse(cx, cy, rx, ry, (255,255,255), 0.82)
    ellipse(cx+28, cy-10, rx*0.55, ry*0.8, (255,255,255), 0.75)
CLIP = None
ring(705, 330, 298, 34, (178, 196, 220))
ring(705, 330, 298, 10, (240, 248, 255), 0.85)
ring(705, 330, 278, 5, (120, 220, 255), 0.55)
for a in range(0, 360, 30):
    x = 705 + 298*math.cos(math.radians(a)); y = 330 + 298*math.sin(math.radians(a))
    ellipse(x, y, 9, 9, (90, 110, 145))
    ellipse(x-3, y-3, 3, 3, (235,245,255))

# floating props: packet, droplets, tiny satellite toy
poly([(92,205),(172,182),(190,258),(112,282)], (240, 92, 70))
poly([(92,205),(172,182),(178,208),(100,230)], (255, 190, 72))
ellipse(140, 238, 24, 18, (255,244,214))
ellipse(140, 238, 13, 9, (246, 150, 70))
for x, y, r in [(250,150,10),(880,760,12),(150,760,9),(930,180,8),(360,880,11)]:
    ellipse(x, y, r, r*1.25, (140, 220, 255), 0.75)
    ellipse(x-r*0.3, y-r*0.35, r*0.3, r*0.3, (255,255,255), 0.9)

# corgi body in suit, tilted floating pose (center-left hero)
ellipse(405, 735, 235, 190, (238, 242, 248), 1, -0.18)          # suit torso
ellipse(405, 760, 205, 155, (205, 218, 235), 0.65, -0.18)
ellipse(390, 705, 128, 105, (255, 255, 255), 0.95, -0.12)        # belly panel
# backpack
poly([(185,560),(285,520),(330,760),(215,820)], (150, 175, 205))
rect(205, 585, 292, 625, (240, 92, 70))
ellipse(248, 675, 34, 34, (90, 190, 235))
ellipse(248, 675, 20, 20, (190, 240, 255))
# legs / boots kicking in zero-g
line(300, 850, 205, 945, 74, (238,242,248))
line(205, 945, 145, 925, 62, (240, 92, 70))
ellipse(132, 920, 48, 30, (205, 62, 52), 1, -0.35)
line(515, 845, 610, 920, 74, (238,242,248))
line(610, 920, 675, 885, 62, (240, 92, 70))
ellipse(690, 878, 50, 30, (205, 62, 52), 1, 0.3)
# tail wagging out of suit
bezier((205,790),(120,760),(105,675),(165,640), 42, (232, 145, 72))
ellipse(168, 638, 30, 26, (255, 244, 224))
# chest controls, patches, hose
rect(330, 650, 478, 745, (52, 72, 110))
for i, c in enumerate([(255,90,80),(255,196,72),(90,220,150),(110,190,255)]):
    ellipse(362+i*34, 682, 12, 12, c)
    ellipse(358+i*34, 678, 4, 4, (255,255,255), 0.9)
rect(348, 708, 460, 728, (170, 235, 255))
ellipse(300, 625, 34, 34, (240, 92, 70))
heart(300, 622, 30, (255, 235, 190))
bezier((250,700),(320,800),(455,815),(520,735), 17, (120, 150, 185))
bezier((250,700),(320,800),(455,815),(520,735), 7, (205, 225, 245))

# arms: left waving, right holding chopsticks toward cup
line(255, 650, 150, 545, 66, (238,242,248))
ellipse(138, 530, 42, 38, (232, 145, 72))
for dx, dy in [(-28,-28),(0,-38),(28,-26)]:
    ellipse(138+dx, 530+dy, 13, 20, (232,145,72), 1, dx/60)
    ellipse(138+dx, 530+dy-8, 6, 8, (255,205,190))
line(540, 665, 690, 610, 66, (238,242,248))
ellipse(705, 605, 40, 36, (232, 145, 72))

# head inside glass helmet
ellipse(405, 405, 238, 238, (190, 230, 255), 0.30)               # helmet glass tint
# ears
poly([(255,300),(285,130),(385,255)], (205, 105, 48))
poly([(285,275),(300,180),(355,255)], (255, 183, 165))
poly([(555,300),(530,125),(435,255)], (205, 105, 48))
poly([(530,275),(518,175),(462,255)], (255, 183, 165))
ellipse(405, 420, 190, 172, (238, 158, 82))                       # head
ellipse(405, 475, 128, 105, (255, 238, 214))                      # muzzle/cheeks
ellipse(315, 455, 58, 42, (255, 205, 150), 0.85, 0.4)
ellipse(498, 455, 58, 42, (255, 205, 150), 0.85, -0.4)
ellipse(405, 330, 92, 62, (255, 244, 224), 0.95)                  # forehead blaze
# happy closed-arc eyes + brows
bezier((292,398),(318,368),(352,368),(372,398), 13, (62, 38, 30))
bezier((445,398),(468,368),(502,368),(525,398), 13, (62, 38, 30))
bezier((300,350),(330,332),(360,336),(375,350), 8, (160, 82, 42))
bezier((448,350),(472,334),(502,336),(518,350), 8, (160, 82, 42))
# nose, open slurp mouth, tongue
ellipse(405, 452, 34, 24, (52, 34, 36))
ellipse(393, 444, 10, 6, (255,255,255), 0.85)
ellipse(405, 522, 52, 42, (120, 42, 48))
ellipse(405, 540, 34, 24, (255, 128, 150))
bezier((360,492),(385,512),(425,512),(452,492), 9, (120, 62, 44))
for x in (368, 442):
    poly([(x-9,498),(x+9,498),(x,522)], (255,255,255))
# blush + freckles
ellipse(300, 500, 34, 18, (255, 130, 130), 0.55, 0.25)
ellipse(512, 500, 34, 18, (255, 130, 130), 0.55, -0.25)
for x, y in [(335,482),(352,490),(462,490),(478,482)]:
    ellipse(x, y, 4, 4, (180, 100, 60), 0.8)
# helmet rim + reflections + collar
ring(405, 405, 242, 26, (225, 235, 248))
ring(405, 405, 242, 7, (255,255,255), 0.9)
bezier((235,285),(300,190),(430,155),(540,215), 20, (255,255,255), 0.55)
bezier((250,320),(285,245),(360,205),(450,200), 9, (255,255,255), 0.65)
ellipse(575, 520, 16, 42, (255,255,255), 0.35, 0.5)
rect(285, 615, 530, 662, (240, 92, 70))
rect(285, 615, 530, 632, (255, 170, 92))

# ramen cup lower right, big and readable
poly([(650,700),(905,700),(868,925),(688,925)], (245, 84, 66))
poly([(650,700),(905,700),(895,770),(662,770)], (255, 190, 72))
ellipse(778, 700, 128, 42, (255, 244, 214))
ellipse(778, 700, 108, 32, (246, 170, 78))
# noodle swirls in broth
for cx, cy, r in [(725,695,30),(790,688,36),(845,700,26),(765,712,24)]:
    ring(cx, cy, r, 7, (255, 226, 140), 0.95)
    ring(cx, cy, r*0.55, 6, (255, 240, 180), 0.95)
# toppings in cup
ellipse(712, 682, 25, 19, (255,255,255))
ellipse(712, 682, 12, 10, (255, 176, 32))
ellipse(848, 686, 22, 22, (255,255,255))
bezier((848,672),(862,686),(848,700),(834,686), 6, (245, 110, 150))
for x, y in [(760,675),(805,718),(735,718)]:
    ellipse(x, y, 13, 8, (72, 190, 110), 1, 0.5)
heart(778, 835, 72, (255, 244, 214), 0.95)
ellipse(778, 828, 20, 15, (245, 84, 66))
# chopsticks from paw to noodles
line(705, 605, 812, 672, 13, (150, 92, 48))
line(718, 632, 838, 682, 13, (176, 112, 58))
line(705, 605, 812, 672, 5, (220, 170, 105))
line(718, 632, 838, 682, 5, (235, 190, 125))

# THE comedy: noodle heart-loop from cup into slurping mouth
bezier((790,675),(700,520),(560,470),(455,515), 17, (255, 214, 110))
bezier((790,675),(700,520),(560,470),(455,515), 8, (255, 240, 180))
bezier((760,665),(640,430),(500,405),(430,505), 13, (255, 200, 92))
bezier((760,665),(640,430),(500,405),(430,505), 6, (255, 236, 170))
# heart loop knot mid-air
heart(618, 455, 58, (255, 214, 110))
heart(618, 455, 40, (255, 240, 180))
# floating egg planet + narutomaki + droplets orbiting
ellipse(858, 470, 52, 42, (255,255,255))
ellipse(858, 470, 27, 24, (255, 176, 32))
ellipse(848, 460, 8, 6, (255,255,255), 0.9)
ring(858, 470, 74, 6, (255, 214, 110), 0.8)
ellipse(255, 905, 38, 38, (255,255,255))
bezier((255,882),(278,905),(255,928),(232,905), 8, (245, 110, 150))
for x, y, r in [(610,330,13),(905,610,11),(585,760,10),(180,360,9)]:
    ellipse(x, y, r, r, (255, 190, 92), 0.9)
    ellipse(x-3, y-3, 3, 3, (255,255,255), 0.9)
# steam hearts rising from cup
for x, y, s, a in [(700,610,34,0.75),(790,575,42,0.65),(875,615,30,0.7)]:
    heart(x, y, s, (255, 205, 215), a)
# sparkle stars
for x, y, s in [(120,120,26),(940,905,30),(565,120,22),(95,610,20)]:
    poly([(x,y-s),(x+s*0.25,y-s*0.25),(x+s,y),(x+s*0.25,y+s*0.25),(x,y+s),(x-s*0.25,y+s*0.25),(x-s,y),(x-s*0.25,y-s*0.25)], (255, 226, 140), 0.95)
# soft vignette
for y in range(0, H, 8):
    for x in range(0, W, 8):
        d = math.hypot(x/W-0.5, y/H-0.5)
        if d > 0.62:
            a = min(0.35, (d-0.62)*0.9)
            for dy in range(8):
                span(y+dy, x, x+7, (10, 12, 34), a)

def downscale():
    out = bytearray(1024*1024*3)
    for y in range(1024):
        for x in range(1024):
            r = g = b = 0
            for dy in range(S):
                base = ((y*S+dy)*W + x*S)*3
                for dx in range(S):
                    i = base + dx*3
                    r += buf[i]; g += buf[i+1]; b += buf[i+2]
            o = (y*1024+x)*3
            out[o], out[o+1], out[o+2] = r//4, g//4, b//4
    return bytes(out)

def png(rgb):
    raw = b"".join(b"\x00" + rgb[y*3072:(y+1)*3072] for y in range(1024))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind+data) & 0xffffffff)
    ihdr = struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b"")

def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    data = png(downscale())
    with open(os.path.join(out_dir, "entry.png"), "wb") as f:
        f.write(data)

if __name__ == "__main__":
    main()
