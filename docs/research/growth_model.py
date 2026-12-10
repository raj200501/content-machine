# Deterministic tier model (res_money section 3) with churn, plus the two "missing middle" scenarios.
TIER = {1: 2500, 2: 25000, 3: 250000, 4: 1500000}
def ramp(a, b, m, m0=1, m1=6):
    if m <= m0: return a
    if m >= m1: return b
    return a + (b - a) * (m - m0) / (m1 - m0)
def run(name, rpd, t0, p1, p2, p3=(0, 0, 1, 6), p4=(0, 0, 1, 6), f=(0.6, 0.6), fm=(1, 6), churn=0.015):
    fol = 7.0; out = []; reach_tot = 0; share1k = []; reels_tot = 0
    for m in range(1, 13):
        reels = rpd * 30.4
        T0 = max(ramp(t0[0], t0[1], m), 0.10 * fol)
        P1 = ramp(p1[0], p1[1], m); P2 = ramp(p2[0], p2[1], m)
        P3 = ramp(p3[0], p3[1], m, p3[2], p3[3]); P4 = ramp(p4[0], p4[1], m, p4[2], p4[3])
        mean = (1 - P1 - P2 - P3 - P4) * T0 + P1 * TIER[1] + P2 * TIER[2] + P3 * TIER[3] + P4 * TIER[4]
        reach = reels * mean; reach_tot += reach; reels_tot += reels
        fol = fol * (1 - churn) + reach * ramp(f[0], f[1], m, fm[0], fm[1]) / 1000
        out.append(round(fol)); share1k.append(round(100 * (P1 + P2 + P3 + P4), 1))
    print(f"{name:22s} Dec={out[-1]:>7} reach={reach_tot/1e6:6.2f}M mean/reel={reach_tot/reels_tot:7.0f} | " + " ".join(f"{x:>6}" for x in out))
    print(f"{'':22s} share>=1k% " + " ".join(f"{x:>5}" for x in share1k))
run("status quo", 4.5, (80, 80), (0, 0), (0, 0), f=(0.6, 0.6), churn=0.01)
run("partial fix", 3, (100, 200), (0.005, 0.04), (0, 0.003), f=(0.6, 1.0))
run("partial+1 travels", 3, (100, 250), (0.01, 0.06), (0, 0.006), p3=(0, 0.0005, 4, 9), f=(0.7, 1.2))
run("base", 3, (150, 400), (0.03, 0.15), (0.002, 0.02), p3=(0, 0.002, 3, 9), f=(0.8, 1.2))
run("good", 3, (200, 600), (0.08, 0.30), (0.01, 0.07), p3=(0, 0.012, 2, 8), p4=(0, 0.002, 4, 10), f=(1.2, 2.2))
run("breakout", 3.5, (300, 900), (0.15, 0.40), (0.03, 0.14), p3=(0.002, 0.04, 2, 7), p4=(0, 0.008, 3, 8), f=(1.5, 3.0))
run("breakout faceless f", 3.5, (300, 900), (0.15, 0.40), (0.03, 0.14), p3=(0.002, 0.04, 2, 7), p4=(0, 0.008, 3, 8), f=(1.0, 1.5))
run("path A", 3.5, (300, 900), (0.15, 0.40), (0.03, 0.14), p3=(0.002, 0.04, 2, 7), p4=(0, 0.008, 3, 8), f=(2.0, 5.0), fm=(1, 7))
# reach needed for 100k at f=1.5
print("reach for 100k at f=1.5 (with ~9% churn):", round(109000/1.5*1000/1e6,1), "M")
