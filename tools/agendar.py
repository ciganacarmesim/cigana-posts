#!/usr/bin/env python3
"""Uso: python3 agendar.py "AAAA-MM-DD <dia>"   (pasta já staged em /mnt/user-data/uploads/...)

Copia as peças do dia para o repo cigana-posts (imagens em JPG), faz commit/push
e gera um payload JSON por post em /home/claude/payloads, prontos para o
createScheduledPost do Metricool (blogId 7823318). A legenda ainda precisa do
ajuste do bloco final (PRESENTE + Me segue) depois.

Reconstruído em 17/12/2026 (o ambiente antigo foi substituído); cópia guardada
no próprio repo em tools/agendar.py. Para usar: cp tools/agendar.py /home/claude/
"""
import json, os, re, shutil, subprocess, sys, unicodedata
from PIL import Image

dia = sys.argv[1]
data = dia.split()[0]
S = f"/mnt/user-data/uploads/Downloads/Cigana Carmesim/3 - Postagens/{dia}"
REPO = "/home/claude/cigana-posts"
OUT = "/home/claude/payloads"
RAW = "https://raw.githubusercontent.com/ciganacarmesim/cigana-posts/main"
TZ = "America/Sao_Paulo"
os.makedirs(OUT, exist_ok=True)


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def pd(h, m):
    h += m // 60
    m %= 60
    return f"{data}T{h:02d}:{m:02d}:00"


def legenda(pasta):
    p = os.path.join(pasta, "LEGENDA.txt")
    if not os.path.exists(p):
        return ""
    t = open(p, encoding="utf-8").read()
    t = re.split(r"\n\s*PRIMEIRO COMENT[ÁA]RIO\s*:", t)[0]
    return t.strip()


def primeiro(pasta):
    p = os.path.join(pasta, "LEGENDA.txt")
    if not os.path.exists(p):
        return ""
    linhas = open(p, encoding="utf-8").read().splitlines()
    for i, l in enumerate(linhas):
        if re.match(r"\s*PRIMEIRO COMENT[ÁA]RIO\s*:", l):
            resto = l.split(":", 1)[1].strip()
            if resto and not resto.startswith("("):
                return resto
            for nxt in linhas[i + 1:]:
                if nxt.strip():
                    return "" if nxt.strip().startswith("(") else nxt.strip()
    return ""


def jpg(src, dst):
    Image.open(src).convert("RGB").save(dst, "JPEG", quality=92)


def video(pasta, tipo):
    vs = sorted(f for f in os.listdir(pasta) if f.lower().endswith(".mp4"))
    pref = {"trial": "TRIAL", "reels": "EDITADO", "pausa": ""}[tipo]
    for v in vs:
        if pref and pref in v.upper():
            return os.path.join(pasta, v)
    vs = [v for v in vs if "PRONTO" not in v.upper()] or vs
    return os.path.join(pasta, vs[0]) if vs else None


def salva(nome, info):
    json.dump(info, open(os.path.join(OUT, nome + ".json"), "w"), ensure_ascii=False)
    print(nome, info["publicationDate"]["dateTime"], len(info.get("text", "")))


dest = os.path.join(REPO, data)
os.makedirs(dest, exist_ok=True)
posts = []
for d in sorted(os.listdir(S)):
    pasta = os.path.join(S, d)
    if not os.path.isdir(pasta):
        continue
    m = re.match(r"(.+?) - (.+?) - postar (\d{1,2})h(\d{2})", d)
    if not m:
        print("ignorado:", d)
        continue
    tipo_txt, nome, h, mi = m.group(1).lower(), m.group(2), int(m.group(3)), int(m.group(4))
    sl = slug(nome)
    base = {"autoPublish": True, "draft": False, "providers": [{"network": "instagram"}]}

    if tipo_txt.startswith("stories"):
        sub = os.path.join(dest, f"stories-{sl}")
        os.makedirs(sub, exist_ok=True)
        pngs = sorted(f for f in os.listdir(pasta) if re.match(r"\d+\.(png|jpg|jpeg)$", f, re.I))
        for i, f in enumerate(pngs):
            n = f"{i+1:02d}.jpg"
            jpg(os.path.join(pasta, f), os.path.join(sub, n))
            info = dict(base, media=[f"{RAW}/{data}/stories-{sl}/{n}"],
                        publicationDate={"dateTime": pd(h, mi + 2 * i), "timezone": TZ},
                        instagramData={"type": "STORY", "isAiGenerated": True})
            posts.append((f"{h:02d}{mi+2*i:02d}-story{i+1}", info))
    elif tipo_txt.startswith("carrossel"):
        sub = os.path.join(dest, f"carrossel-{sl}")
        os.makedirs(sub, exist_ok=True)
        pngs = sorted(f for f in os.listdir(pasta) if re.match(r"\d+\.(png|jpg|jpeg)$", f, re.I))
        media = []
        for i, f in enumerate(pngs):
            n = f"{i+1:02d}.jpg"
            jpg(os.path.join(pasta, f), os.path.join(sub, n))
            media.append(f"{RAW}/{data}/carrossel-{sl}/{n}")
        info = dict(base, text=legenda(pasta), media=media,
                    publicationDate={"dateTime": pd(h, mi), "timezone": TZ},
                    instagramData={"type": "POST", "isAiGenerated": True},
                    firstCommentText=primeiro(pasta))
        posts.append((f"{h:02d}{mi:02d}-carrossel", info))
    else:
        tipo = "trial" if tipo_txt.startswith("trial") else ("pausa" if tipo_txt.startswith("pausa") else "reels")
        v = video(pasta, tipo)
        if not v:
            print("sem vídeo:", d)
            continue
        vn = f"{tipo}-{sl}.mp4"
        shutil.copy(v, os.path.join(dest, vn))
        ig = {"type": "TRIAL_REEL" if tipo == "trial" else "REEL", "isAiGenerated": True}
        if tipo != "trial":
            ig["showReelOnFeed"] = True
        info = dict(base, text=legenda(pasta), media=[f"{RAW}/{data}/{vn}"],
                    publicationDate={"dateTime": pd(h, mi), "timezone": TZ},
                    instagramData=ig, firstCommentText=primeiro(pasta))
        capa = os.path.join(pasta, "capa.jpg")
        if os.path.exists(capa):
            cn = f"capa-{tipo}-{sl}.jpg"
            shutil.copy(capa, os.path.join(dest, cn))
            info["videoThumbnailUrl"] = f"{RAW}/{data}/{cn}"
        else:
            info["videoCoverMilliseconds"] = 100
        posts.append((f"{h:02d}{mi:02d}-{tipo}", info))

r = subprocess.run(f'cd {REPO} && git add -A && git commit -q -m "Conteúdo de {dia}" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" -m "Claude-Session: https://claude.ai/code/session_01C9eNpf8aUh4JpicKpxwAeg" && git push -q origin main',
                   shell=True, capture_output=True, text=True)
print("push:", r.returncode, r.stderr.strip()[-300:])
for nome, info in posts:
    salva(nome, info)
