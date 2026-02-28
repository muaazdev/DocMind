"""Generate DocMind architecture diagram as PNG using Pillow."""
import math
from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG = "#0f1117"
FG = "#e2e8f0"
MUTED = "#94a3b8"

img = Image.new("RGB", (W, H), BG)
d = ImageDraw.Draw(img)

try:
    BOLD = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 14)
    REG  = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    SM   = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11)
    TITLE= ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
except Exception:
    BOLD = REG = SM = TITLE = ImageFont.load_default()


def draw_box(x, y, w, h, dark, light, title, lines=()):
    d.rounded_rectangle([x+3, y+3, x+w+3, y+h+3], radius=8, fill="#00000088")
    d.rounded_rectangle([x, y, x+w, y+h], radius=8, fill=dark, outline=light, width=2)
    d.rounded_rectangle([x, y, x+w, y+20], radius=8, fill=light)
    d.rectangle([x, y+12, x+w, y+20], fill=light)
    tw = d.textlength(title, font=BOLD)
    d.text((x+(w-tw)/2, y+3), title, font=BOLD, fill=BG)
    for i, line in enumerate(lines):
        d.text((x+10, y+28+i*18), line, font=SM, fill=MUTED)


def draw_arrow(x1, y1, x2, y2, col="#64748b", label=""):
    d.line([x1, y1, x2, y2], fill=col, width=2)
    angle = math.atan2(y2-y1, x2-x1)
    for da in (0.5, -0.5):
        ax = x2 - 9*math.cos(angle-da)
        ay = y2 - 9*math.sin(angle-da)
        d.line([int(x2), int(y2), int(ax), int(ay)], fill=col, width=2)
    if label:
        mx, my = (x1+x2)//2, (y1+y2)//2
        d.text((mx+3, my-14), label, font=SM, fill=col)


# ── Title ─────────────────────────────────────────────────────────────────────
t = "DocMind  —  Multi-Tenant RAG Architecture"
d.text(((W - d.textlength(t, font=TITLE))/2, 14), t, font=TITLE, fill=FG)

# ── TOP ROW ───────────────────────────────────────────────────────────────────

# Frontend  (blue)
draw_box(30, 60, 175, 170, "#1d4ed8", "#3b82f6", "Frontend",
         ["Next.js 15 · Port 3000", "• Login / Auth UI",
          "• Documents (upload)", "• Chat  (SSE stream)",
          "• Evaluation dashboard"])

# FastAPI  (purple)
draw_box(250, 60, 185, 170, "#5b21b6", "#8b5cf6", "FastAPI  /v1",
         ["Python 3.12 · Port 8000", "• /auth  (tenant + key)",
          "• /documents  (upload)", "• /chat  (SSE stream)",
          "• /evaluation + /analytics"])

# RAG Core  (green)
draw_box(480, 60, 330, 170, "#064e3b", "#10b981", "RAG Core",
         ["Hybrid Search  +  Rerank  +  Generate",
          "• Embedder   text-embedding-3-small",
          "• BM25 Index   rank_bm25 (Redis cache)",
          "• RRF Merge    Dense ‖ Sparse → top-20",
          "• Reranker     Cohere rerank-english-v3",
          "• Generator    GPT-5-mini  (SSE stream)"])

# Ingestion  (sky)
draw_box(855, 60, 395, 170, "#0c2d48", "#0ea5e9", "Ingestion Pipeline",
         ["Async Background  ·  Redis job tracking",
          "• Parse    PDF / DOCX / TXT / CSV",
          "• Chunk    Adaptive (FAQ/Report/Legal)",
          "• Embed    OpenAI batch · 100/request",
          "• Store    ChromaDB (dev) / Pinecone (prod)",
          "• Stages   queued → parsing → … → ready"])

# ── ARROWS ROW 1 ──────────────────────────────────────────────────────────────
draw_arrow(205, 145, 248, 145, "#3b82f6", "X-API-Key")
draw_arrow(435, 145, 478, 145, "#8b5cf6", "query")
draw_arrow(810, 145, 853, 145, "#0ea5e9", "upload")

# ── BOTTOM ROW: Data stores ────────────────────────────────────────────────────
store_y = 290

draw_box(30,  store_y, 260, 160, "#78350f", "#f59e0b", "PostgreSQL 17",
         ["Port 5432", "• Tenant  •  Document",
          "• Chunk   •  Conversation",
          "• Message •  QueryLog", "• EvalResult"])

draw_box(330, store_y, 260, 160, "#7f1d1d", "#ef4444", "Redis 7",
         ["Port 6379", "• Ingestion job status",
          "• BM25 index  (TTL 1 h)",
          "• Conversation memory  (TTL 24 h)",
          "• Rerank cache  (TTL 30 min)"])

draw_box(630, store_y, 260, 160, "#0c2540", "#38bdf8", "ChromaDB 1.5",
         ["Port 8001  (dev)", "• Dense vector embeddings",
          "• Tenant namespace isolation",
          "• Key: {tenant_id}_{collection}",
          "• Swap: VECTOR_STORE=pinecone"])

draw_box(930, store_y, 320, 160, "#2d1b69", "#a78bfa", "External APIs",
         ["", "• OpenAI   GPT-5-mini  (chat)",
          "• OpenAI   text-embedding-3-small",
          "• Cohere   rerank-english-v3.0",
          "• RAGAS    evaluation scoring"])

# ── ARROWS ROW 2 (FastAPI / RAG → stores) ─────────────────────────────────────
# FastAPI → Postgres
draw_arrow(340, 230, 160, store_y, "#f59e0b")
# RAG Core → Redis
draw_arrow(645, 230, 460, store_y, "#ef4444")
# RAG/Ingestion → ChromaDB
draw_arrow(840, 220, 760, store_y, "#38bdf8")
# RAG Core → External APIs
draw_arrow(810, 200, 1090, store_y, "#a78bfa")

# ── Auth flow note ─────────────────────────────────────────────────────────────
note = (
    "Multi-tenancy: every DB row carries tenant_id  •  "
    "ChromaDB namespaced as {tenant_id}_{collection}  •  "
    "Auth: X-API-Key header → bcrypt-hashed in PostgreSQL"
)
nw = d.textlength(note, font=SM)
d.rounded_rectangle([30, 478, W-30, 500], radius=5, fill="#1e293b", outline="#334155", width=1)
d.text(((W-nw)/2, 483), note, font=SM, fill=MUTED)

# ── Legend ─────────────────────────────────────────────────────────────────────
items = [("#3b82f6","Frontend"), ("#8b5cf6","FastAPI"), ("#10b981","RAG Core"),
         ("#0ea5e9","Ingestion"), ("#f59e0b","PostgreSQL"),
         ("#ef4444","Redis"), ("#38bdf8","ChromaDB"), ("#a78bfa","Ext APIs")]
lx = 50
d.text((lx-10, 522), "Legend:", font=SM, fill=MUTED)
for col, lbl in items:
    d.rounded_rectangle([lx, 540, lx+12, 552], radius=2, fill=col)
    d.text((lx+16, 538), lbl, font=SM, fill=FG)
    lx += int(d.textlength(lbl, font=SM)) + 36

img.save("/tmp/architecture.png", "PNG")
print("Done → /tmp/architecture.png")
