"""Generates docs/architecture.png and docs/alert_flow.png"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

C = {"in": "#DDEBF7", "proc": "#E2F0D9", "store": "#FFF2CC", "out": "#FCE4D6", "ai": "#E4DFEC"}


def box(ax, x, y, w, h, text, kind, fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.12",
                                fc=C[kind], ec="#444", lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, x1, y1, x2, y2, label=""):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", lw=1.5, color="#333"))
    if label:
        ax.text((x1 + x2) / 2, (y1 + y2) / 2 + 0.12, label, ha="center", fontsize=7.5, style="italic")


# ---------------- architecture
fig, ax = plt.subplots(figsize=(13, 7.6)); ax.set_xlim(0, 13); ax.set_ylim(0, 7.6); ax.axis("off")
ax.text(6.5, 7.3, "Drone Security Analyst Agent - Architecture", ha="center", fontsize=14, weight="bold")
X = [0.2, 3.5, 6.8, 10.1]; W = 2.7; H = 1.35
R1, R2, R3 = 5.4, 3.1, 0.8
box(ax, X[0], R1, W, H, "Docked drone (simulated)\nvideo keyframes +\ntelemetry stream", "in")
box(ax, X[1], R1, W, H, "VLM / captioner\nsimulated text now;\nBLIP-2 / LLaVA / Claude\nvision in production", "ai")
box(ax, X[2], R1, W, H, "Ingest + validation\nFrame.from_dict\nbad records skipped\nand logged", "proc")
box(ax, X[3], R1, W, H, "Extractor\ndescription -> Detections\n(kind, colour, make,\nactivity, zone)", "proc")
box(ax, X[3], R2, W, H, "Context memory\nper-object tracks per day\nvisit state machine\ndwell episodes", "proc")
box(ax, X[2], R2, W, H, "Alert engine\n8 detection + 3 telemetry\nrules, cooldown de-dup", "proc")
box(ax, X[1], R2, W, H, "Outputs\nlogs, ranked alerts,\nrecommended actions", "out")
box(ax, X[0], R2, W, H, "Operator / owner\nCLI today; dashboard,\nmobile push, chat next", "out")
box(ax, X[0], R3, W, H, "Analyst agent (Q&A)\nintent router, summary,\nfollow-up questions,\noptional LLM fallback", "ai")
box(ax, X[1], R3, W, H, "Semantic index\nsynonym-expanded TF-IDF\n(embeddings = next step)", "store")
box(ax, X[2], R3, W, H, "SQLite frame index\nframes / detections / alerts\nFTS5 + B-tree on time,\ntime-of-day, label, zone", "store")
box(ax, X[3], R3, W, H, "Config / policy\nnight hours, known vehicles,\nzones, thresholds", "in")
def hv(x1, y1, x2, y2, label="", dy=0.12):
    arrow(ax, x1, y1, x2, y2); 
    if label: ax.text((x1+x2)/2, (y1+y2)/2+dy, label, ha="center", fontsize=7.5, style="italic")
m = H / 2
hv(X[0]+W, R1+m, X[1], R1+m, "frames")
hv(X[1]+W, R1+m, X[2], R1+m, "text + telemetry")
hv(X[2]+W, R1+m, X[3], R1+m)
hv(X[3]+W/2, R1, X[3]+W/2, R2+H, "detections", dy=0)
hv(X[3], R2+m, X[2]+W, R2+m, "observations")
hv(X[2], R2+m, X[1]+W, R2+m, "alerts")
hv(X[1], R2+m, X[0]+W, R2+m)
hv(X[2]+W/2, R2, X[2]+W/2, R3+H, "store", dy=0)
hv(X[2], R3+m, X[1]+W, R3+m, "frame text")
hv(X[1], R3+m, X[0]+W, R3+m, "retrieve")
hv(X[0]+W/2, R3+H, X[0]+W/2, R2, "questions / answers", dy=0)
hv(X[3], R3+H, X[2]+W, R2, "")
ax.annotate("", xy=(X[2]+W/2, R3), xytext=(X[0]+W/2, R3), arrowprops=dict(arrowstyle="->", lw=1.5, color="#333", connectionstyle="arc3,rad=0.22"))
ax.text(X[1]+W/2+0.4, R3-0.45, "SQL queries (time / object / zone)", fontsize=7.5, style="italic", ha="center")
plt.savefig("docs/architecture.png", dpi=170, bbox_inches="tight"); plt.close()

# ---------------- alert flow
fig, ax = plt.subplots(figsize=(12, 6.2)); ax.set_xlim(0, 12); ax.set_ylim(0, 6.2); ax.axis("off")
ax.text(6, 5.95, "Alert decision flow (per detection)", ha="center", fontsize=14, weight="bold")
box(ax, 0.2, 2.6, 2.0, 1.0, "Detection +\ncontext observation", "in")
rules = [("Hazard (fire / smoke)", "CRITICAL"), ("Climbing / tampering", "CRITICAL"),
         ("Weapon carried", "CRITICAL"), ("Tool carried / restricted zone (night)", "HIGH"),
         ("Unknown vehicle at night", "HIGH"), ("Person loitering at night", "HIGH"),
         ("Daytime loitering > 2 min / presence at night", "MEDIUM"), ("Vehicle's 2nd+ visit today", "INFO")]
col = {"CRITICAL": "#F4B183", "HIGH": "#FFD966", "MEDIUM": "#FFF2CC", "INFO": "#DDEBF7"}
for i, (r, s) in enumerate(rules):
    y = 5.2 - i * 0.62
    ax.add_patch(FancyBboxPatch((3.3, y), 4.6, 0.5, boxstyle="round,pad=0.02,rounding_size=0.08", fc="white", ec="#444"))
    ax.text(5.6, y + 0.25, r, ha="center", va="center", fontsize=8.5)
    ax.add_patch(FancyBboxPatch((8.0, y), 1.1, 0.5, boxstyle="round,pad=0.02,rounding_size=0.08", fc=col[s], ec="#444"))
    ax.text(8.55, y + 0.25, s, ha="center", va="center", fontsize=8, weight="bold")
    arrow(ax, 2.2, 3.1, 3.3, y + 0.25)
box(ax, 9.7, 2.6, 2.1, 1.0, "Cooldown de-dup\n(rule, entity, zone)\n10 min", "proc")
box(ax, 9.7, 0.8, 2.1, 1.0, "Alert + recommended\naction -> index", "out")
for i in range(len(rules)):
    yy = 5.2 - i * 0.62 + 0.25
    ax.plot([9.1, 9.4], [yy, yy], color="#333", lw=1)
ax.plot([9.4, 9.4], [5.45, 0.95 + 0.25 - 0.0], color="#333", lw=1)
arrow(ax, 9.4, 3.1, 9.7, 3.1); arrow(ax, 10.75, 2.6, 10.75, 1.8)
ax.text(0.1, 0.35, "Telemetry rules (separate path):\nbattery < 20 / < 10 %\naltitude > 60 m\noutside geofence", fontsize=8,
        bbox=dict(boxstyle="round", fc=C["store"], ec="#444"))
plt.savefig("docs/alert_flow.png", dpi=170, bbox_inches="tight"); plt.close()
print("ok")
