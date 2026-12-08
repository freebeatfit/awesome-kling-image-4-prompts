#!/usr/bin/env python3
import argparse
import re
from dataclasses import dataclass
from html import escape
from pathlib import Path
from urllib.parse import urlencode

try:
    from .sync import CATEGORIES, ROOT, read_local, write_if_changed
except ImportError:
    from sync import CATEGORIES, ROOT, read_local, write_if_changed

TOOL = "https://freebeat.ai/kling-image-4-ai-image-generator"
REPO = "https://github.com/freebeatfit/awesome-kling-image-4-prompts"
README_LIMIT = 512_000
HERO_IDS = ("k4-009", "k4-072", "k4-071", "k4-008")


@dataclass(frozen=True)
class Labels:
    language: str
    counts: str
    make: str
    intro: str
    comparison: str
    columns: tuple
    rows: tuple
    contents: str
    categories: tuple
    prompt: str
    full_prompt: str
    try_it: str
    skill: str
    skill_text: str
    add: str
    issue: str
    pull_request: str
    star: str
    credits: str
    credit_text: str


LABELS = {
    "en": Labels(
        "English",
        "{prompts} prompts from {creators} creators, updated daily",
        "Generate an image now",
        "Kling Image 4.0 by Kuaishou generates and edits **native 2K, 4K, and 8K images** with up to "
        "**2,000 characters of text in 7 languages**, up to **10 reference images**, and **Series mode** "
        "(2–10 consistent shots). It ranks **#6 in Image Editing** and **#9 in Text-to-Image** on Artificial Analysis.",
        "README vs one-click on Freebeat",
        ("README", "One-click on Freebeat"),
        (
            ("Prompt", "Copy, paste, adjust", "Already filled in, click generate"),
            ("Resolution", "Check each host's resolution cap", "Native **2K, 4K, and 8K** in one web tool"),
            ("Mode", "Switch tools for edits", "Text-to-image and image editing in one workspace"),
            ("Aspect ratio", "Set dimensions by hand", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("Start", "New account at every tool", "**Free credits on sign-up**"),
        ),
        "Contents",
        (
            "Posters & Typography",
            "Photo Editing & Restyling",
            "Portraits & Fashion",
            "Product & Commercial",
            "Storyboards & Series",
            "E-Commerce & Decks",
            "Lifestyle & Documentary",
            "Food & Drink",
            "Landscapes & Wildlife",
            "Architecture & Interiors",
            "Illustration, Anime & 3D",
            "More",
        ),
        "Prompt",
        "Read the full prompt",
        "Try it on Freebeat",
        "Install as a skill",
        "Use these prompts in Claude Code or Codex.",
        "Add a prompt",
        "Submit an issue",
        "Open a pull request",
        "Star this repo to find it again.",
        "Credits",
        "Prompts and previews belong to the creators linked on each entry.",
    ),
    "pt": Labels(
        "Português",
        "{prompts} prompts de {creators} criadores, com atualização diária",
        "Crie uma imagem agora",
        "O Kling Image 4.0 da Kuaishou gera e edita **imagens nativas em 2K, 4K e 8K**, com até "
        "**2.000 caracteres de texto em 7 idiomas**, até **10 imagens de referência** e **modo Series** "
        "(2 a 10 imagens consistentes). Ocupa o **6º lugar em edição de imagem** e o **9º em texto para imagem** no Artificial Analysis.",
        "README vs. um clique no Freebeat",
        ("README", "Um clique no Freebeat"),
        (
            ("Prompt", "Copie, cole e ajuste", "Já preenchido, é só clicar em gerar"),
            ("Resolução", "Conferir o limite de cada plataforma", "**2K, 4K e 8K** nativos na web"),
            ("Modo", "Trocar de ferramenta para editar", "Texto para imagem e edição no mesmo espaço"),
            ("Proporção", "Configurar manualmente", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("Início", "Uma conta nova em cada ferramenta", "**Créditos grátis ao cadastrar**"),
        ),
        "Índice",
        (
            "Pôsteres e tipografia",
            "Edição de fotos e reestilização",
            "Retratos e moda",
            "Produto e comercial",
            "Storyboards e séries",
            "E-commerce e apresentações",
            "Cotidiano e documental",
            "Comida e bebida",
            "Paisagens e natureza",
            "Arquitetura e interiores",
            "Ilustração, anime e 3D",
            "Mais",
        ),
        "Prompt",
        "Leia o prompt completo",
        "Experimente no Freebeat",
        "Instale como skill",
        "Use estes prompts no Claude Code ou no Codex.",
        "Adicione um prompt",
        "Abra uma issue",
        "Abra um pull request",
        "Dê uma estrela ao repositório para encontrá-lo de novo.",
        "Créditos",
        "Os prompts e as prévias pertencem aos criadores citados em cada item.",
    ),
    "es": Labels(
        "Español",
        "{prompts} prompts de {creators} creadores, con actualizaciones diarias",
        "Genera una imagen ahora",
        "Kling Image 4.0 de Kuaishou genera y edita **imágenes nativas en 2K, 4K y 8K**, con hasta "
        "**2.000 caracteres de texto en 7 idiomas**, hasta **10 imágenes de referencia** y **modo Series** "
        "(2 a 10 imágenes consistentes). Ocupa el **puesto n.º 6 en edición de imagen** y el **n.º 9 en texto a imagen** en Artificial Analysis.",
        "README vs. un clic en Freebeat",
        ("README", "Un clic en Freebeat"),
        (
            ("Prompt", "Copia, pega y ajusta", "Ya rellenado, pulsa generar"),
            ("Resolución", "Comprobar el límite de cada herramienta", "**2K, 4K y 8K** nativos en la web"),
            ("Modo", "Cambiar de app para editar", "Texto a imagen y edición en un solo espacio"),
            ("Proporción", "Ajustarla a mano", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("Inicio", "Cuenta nueva en cada herramienta", "**Créditos gratis al registrarte**"),
        ),
        "Índice",
        (
            "Pósteres y tipografía",
            "Edición de fotos y restyling",
            "Retratos y moda",
            "Producto y comercial",
            "Storyboards y series",
            "E-commerce y presentaciones",
            "Vida cotidiana y documental",
            "Comida y bebida",
            "Paisajes y naturaleza",
            "Arquitectura e interiores",
            "Ilustración, anime y 3D",
            "Más",
        ),
        "Prompt",
        "Lee el prompt completo",
        "Pruébalo en Freebeat",
        "Instala la skill",
        "Usa estos prompts en Claude Code o Codex.",
        "Añade un prompt",
        "Abre una issue",
        "Abre un pull request",
        "Dale una estrella al repositorio para volver a encontrarlo.",
        "Créditos",
        "Los prompts y las vistas previas pertenecen a los creadores enlazados en cada entrada.",
    ),
    "ja": Labels(
        "日本語",
        "{creators} 人のクリエイターによる {prompts} 件のプロンプトを毎日更新",
        "今すぐ画像を生成する",
        "Kuaishou の Kling Image 4.0 は、**ネイティブ 2K / 4K / 8K の画像生成と編集**に対応し、"
        "**7 言語・最大 2,000 文字のテキスト描画**、**最大 10 枚の参照画像**、**Series モード**（一貫した 2〜10 枚生成）を備えています。"
        "Artificial Analysis のランキングで**画像編集 6 位**・**テキストから画像生成 9 位**です。",
        "README でコピー vs. Freebeat でワンクリック",
        ("README", "Freebeat でワンクリック"),
        (
            ("プロンプト", "コピーして貼り付け、微調整", "入力済み、生成を押すだけ"),
            ("解像度", "サービスごとの上限を確認", "Web 上でネイティブ **2K / 4K / 8K**"),
            ("モード", "編集のたびにツールを切り替え", "テキスト生成と画像編集を 1 か所で"),
            ("アスペクト比", "手動で設定", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("始め方", "ツールごとにアカウント作成", "**登録時に無料クレジット付与**"),
        ),
        "目次",
        (
            "ポスター・タイポグラフィ",
            "写真編集・リスタイル",
            "ポートレート・ファッション",
            "プロダクト・広告",
            "絵コンテ・シリーズ",
            "EC・スライド",
            "日常・ドキュメンタリー",
            "フード・ドリンク",
            "風景・ネイチャー",
            "建築・インテリア",
            "イラスト・アニメ・3D",
            "その他",
        ),
        "プロンプト",
        "プロンプト全文を見る",
        "Freebeat で試す",
        "スキルとしてインストール",
        "Claude Code や Codex でプロンプトを活用できます。",
        "プロンプトを追加",
        "Issue を作成",
        "プルリクエストを作成",
        "また見つけられるように、このリポジトリにスターを付けてください。",
        "クレジット",
        "プロンプトとプレビューは各項目に記載したクリエイターのものです。",
    ),
    "ko": Labels(
        "한국어",
        "크리에이터 {creators}명의 프롬프트 {prompts}개, 매일 업데이트",
        "지금 이미지 만들기",
        "Kuaishou의 Kling Image 4.0은 **네이티브 2K·4K·8K 이미지 생성 및 편집**을 지원하며, "
        "**7개 언어 최대 2,000자 텍스트 렌더링**, **최대 10장의 참조 이미지**, **Series 모드**(일관된 2~10장 생성)를 제공합니다. "
        "Artificial Analysis 기준 **이미지 편집 6위**, **텍스트-이미지 9위**입니다.",
        "README 복사 vs. Freebeat 원클릭",
        ("README", "Freebeat에서 원클릭"),
        (
            ("프롬프트", "복사, 붙여넣기, 수정", "이미 입력됨, 생성만 클릭"),
            ("해상도", "플랫폼별 해상도 제한 확인", "웹에서 네이티브 **2K·4K·8K** 지원"),
            ("모드", "편집할 때마다 도구 전환", "텍스트 생성과 이미지 편집을 한 곳에서"),
            ("화면 비율", "직접 설정", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("시작", "도구마다 새 계정 만들기", "**가입 시 무료 크레딧 제공**"),
        ),
        "목차",
        (
            "포스터 및 타이포그래피",
            "사진 편집 및 리스타일",
            "인물 및 패션",
            "제품 및 상업 촬영",
            "스토리보드 및 시리즈",
            "이커머스 및 슬라이드",
            "일상 및 다큐멘터리",
            "음식 및 음료",
            "풍경 및 자연",
            "건축 및 인테리어",
            "일러스트·애니메이션·3D",
            "기타",
        ),
        "프롬프트",
        "전체 프롬프트 보기",
        "Freebeat에서 사용해 보기",
        "스킬 설치",
        "Claude Code나 Codex에서 이 프롬프트를 사용하세요.",
        "프롬프트 추가",
        "이슈 등록",
        "풀 리퀘스트 열기",
        "다시 찾을 수 있도록 저장소에 별을 남겨 주세요.",
        "크레딧",
        "프롬프트와 미리보기는 각 항목에 링크된 크리에이터의 것입니다.",
    ),
    "de": Labels(
        "Deutsch",
        "{prompts} Prompts von {creators} Kreativen, täglich aktualisiert",
        "Jetzt ein Bild erstellen",
        "Kling Image 4.0 von Kuaishou erstellt und bearbeitet **native 2K-, 4K- und 8K-Bilder** mit bis zu "
        "**2.000 Zeichen Text in 7 Sprachen**, bis zu **10 Referenzbildern** und dem **Series-Modus** "
        "(2–10 konsistente Aufnahmen). Bei Artificial Analysis belegt es **Platz 6 in Bildbearbeitung** und **Platz 9 in Text-zu-Bild**.",
        "README vs. ein Klick in Freebeat",
        ("README", "Ein Klick in Freebeat"),
        (
            ("Prompt", "Kopieren, einfügen, anpassen", "Schon ausgefüllt, auf Erstellen klicken"),
            ("Auflösung", "Limit jedes Anbieters prüfen", "Natives **2K, 4K und 8K** im Web-Tool"),
            ("Modus", "Für Bearbeitungen das Tool wechseln", "Text-zu-Bild und Bildbearbeitung an einem Ort"),
            ("Format", "Selbst einstellen", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("Start", "Neues Konto bei jedem Tool", "**Gratis-Credits bei Anmeldung**"),
        ),
        "Inhalt",
        (
            "Poster & Typografie",
            "Fotobearbeitung & Restyling",
            "Porträts & Mode",
            "Produkt & Werbung",
            "Storyboards & Serien",
            "E-Commerce & Decks",
            "Alltag & Dokumentation",
            "Essen & Trinken",
            "Landschaften & Natur",
            "Architektur & Interieur",
            "Illustration, Anime & 3D",
            "Mehr",
        ),
        "Prompt",
        "Ganzen Prompt lesen",
        "In Freebeat ausprobieren",
        "Als Skill installieren",
        "Nutze diese Prompts in Claude Code oder Codex.",
        "Prompt hinzufügen",
        "Issue erstellen",
        "Pull Request öffnen",
        "Gib dem Repository einen Stern, damit du es wiederfindest.",
        "Danksagung",
        "Prompts und Vorschaubilder gehören den verlinkten Kreativen.",
    ),
    "fr": Labels(
        "Français",
        "{prompts} prompts de {creators} créateurs, mis à jour chaque jour",
        "Créer une image maintenant",
        "Kling Image 4.0 de Kuaishou génère et retouche des **images natives en 2K, 4K et 8K** avec jusqu'à "
        "**2 000 caractères de texte en 7 langues**, jusqu'à **10 images de référence** et le **mode Series** "
        "(2 à 10 visuels cohérents). Il se classe **n° 6 en retouche d'image** et **n° 9 en texte vers image** sur Artificial Analysis.",
        "README vs. un clic sur Freebeat",
        ("README", "Un clic sur Freebeat"),
        (
            ("Prompt", "Copiez, collez, ajustez", "Déjà rempli, cliquez sur générer"),
            ("Résolution", "Vérifier le plafond de chaque hôte", "**2K, 4K et 8K** natifs dans le navigateur"),
            ("Mode", "Changer d'outil pour retoucher", "Texte vers image et retouche au même endroit"),
            ("Format", "Régler les dimensions à la main", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("Départ", "Un nouveau compte sur chaque outil", "**Crédits gratuits à l'inscription**"),
        ),
        "Sommaire",
        (
            "Affiches et typographie",
            "Retouche photo et restyling",
            "Portraits et mode",
            "Produit et publicité",
            "Storyboards et séries",
            "E-commerce et présentations",
            "Vie quotidienne et documentaire",
            "Cuisine et boissons",
            "Paysages et faune",
            "Architecture et intérieurs",
            "Illustration, anime et 3D",
            "Autres",
        ),
        "Prompt",
        "Lire le prompt complet",
        "Essayer sur Freebeat",
        "Installer comme skill",
        "Utilisez ces prompts dans Claude Code ou Codex.",
        "Ajouter un prompt",
        "Ouvrir une issue",
        "Ouvrir une pull request",
        "Ajoutez une étoile au dépôt pour le retrouver.",
        "Crédits",
        "Les prompts et aperçus appartiennent aux créateurs cités sur chaque entrée.",
    ),
    "zh-CN": Labels(
        "简体中文",
        "收录 {creators} 位创作者的 {prompts} 条提示词，每日更新",
        "立即生成图片",
        "快手可灵图片 4.0（Kling Image 4.0）支持**原生 2K / 4K / 8K 图像生成与编辑**，单图可准确渲染"
        "**7 种语言、最多 2,000 字符**，支持**最多 10 张参考图**与 **Series 组图模式**（2–10 张一致画面）。"
        "在 Artificial Analysis 榜单中位列**图像编辑第 6**、**文生图第 9**。",
        "README 复制 vs. 在 Freebeat 一键生成",
        ("README", "在 Freebeat 一键生成"),
        (
            ("提示词", "复制、粘贴、自己调", "已填好，直接点生成"),
            ("分辨率", "逐个平台查清晰度上限", "网页工具直出原生 **2K / 4K / 8K**"),
            ("模式", "修图与生图来回切工具", "文生图与图像编辑同界面完成"),
            ("画幅比例", "手动设置尺寸", "1:1 · 16:9 · 9:16 · 4:3 · 3:4 · 3:2 · 2:3 · 21:9"),
            ("上手", "每个工具都要重新注册", "**注册即赠免费积分**"),
        ),
        "目录",
        (
            "海报与文字排版",
            "修图与风格重绘",
            "人像与时尚",
            "产品与商业摄影",
            "分镜与组图系列",
            "电商详情页与演示文稿",
            "生活纪实与电影感",
            "美食与饮品",
            "风景与自然生态",
            "建筑与室内空间",
            "插画、动漫与 3D",
            "更多",
        ),
        "提示词",
        "阅读完整提示词",
        "在 Freebeat 试做",
        "安装为技能",
        "在 Claude Code 或 Codex 中使用这些提示词。",
        "提交提示词",
        "提交 Issue",
        "发起 Pull Request",
        "给仓库点个 Star，下次直接找到。",
        "鸣谢",
        "提示词和预览图归每条所链接的创作者所有。",
    ),
}


def freebeat_url(prompt_id=None):
    query = {"prompt_id": prompt_id} if prompt_id else {}
    query.update(utm_source="github", utm_medium="awesome_repo", utm_campaign="kling-image-4")
    return f"{TOOL}?{urlencode(query)}"


def readme_path(language):
    return Path("README.md" if language == "en" else f"README.{language}.md")


def code_block(prompt):
    longest = max((len(run) for run in re.findall(r"`+", prompt)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}text\n{prompt}\n{fence}"


def image_link(entry, width, prefix=""):
    url = escape(freebeat_url(entry["id"]), quote=True)
    title = escape(entry["title"], quote=True)
    path = f"{prefix}previews/{entry['id']}.jpg"
    return f'<a href="{url}"><img src="{path}" width="{width}" alt="{title}" title="{title}"></a>'


def rank(entry):
    clean_first = 0 if entry.get("watermark") == "no" else 1
    return clean_first, entry["id"]


def hero(grouped):
    entries = [entry for group in grouped.values() for entry in group]
    by_id = {entry["id"]: entry for entry in entries}
    picks = [by_id[eid] for eid in HERO_IDS if eid in by_id]
    if len(picks) < 4:
        picked = {entry["id"] for entry in picks}
        extras = sorted((entry for entry in entries if entry["id"] not in picked), key=rank)
        picks.extend(extras[: 4 - len(picks)])
    return picks[:4]


def render_entry(entry, labels, compact, prefix=""):
    entry_id = entry["id"]
    text = entry["prompt"]
    lines = [
        f'<a id="{entry_id}"></a>',
        f"### {escape(entry['title'])}",
        "",
        image_link(entry, 260, prefix),
        "",
        f"[{entry['creator']}]({entry['post_url']}) · **[{labels.try_it} →]({freebeat_url(entry_id)})**",
        "",
        "<details>",
        f"<summary>{labels.prompt}</summary>",
        "",
        code_block("\n".join(text.splitlines()[:3])[:250] + "…" if compact else text),
        "",
    ]
    if compact:
        lines += [f"[{labels.full_prompt}](prompts/{entry['category']}.md#{entry_id})", ""]
    lines += ["</details>", ""]
    return "\n".join(lines)


def render_readme(language, grouped, compact):
    labels = LABELS[language]
    entries = [entry for group in grouped.values() for entry in group]
    names = dict(zip(CATEGORIES, labels.categories, strict=True))
    language_row = " | ".join(
        f"**{other.language}**" if code == language else f"[{other.language}]({readme_path(code)})"
        for code, other in LABELS.items()
    )
    counts = labels.counts.format(prompts=len(entries), creators=len({e["creator"].lower() for e in entries}))
    lines = [language_row, "", "# Awesome Kling Image 4.0 Prompts", ""]
    images = hero(grouped)
    if images:
        cells = " ".join(image_link(entry, 195) for entry in images)
        lines.append(f'<p align="center">{cells}</p>')
    lines += [
        "",
        f"**{counts}**",
        "",
        f"**[▶ {labels.make} →]({freebeat_url()})**",
        "",
        labels.intro,
        "",
        f"## {labels.comparison}",
        "",
        f"|  | {labels.columns[0]} | {labels.columns[1]} |",
        "| --- | --- | --- |",
    ]
    lines.extend(f"| **{aspect}** | {copy} | {click} |" for aspect, copy, click in labels.rows)
    lines += ["", f"## {labels.contents}", ""]
    lines.extend(f"- [{names[key]}](#{key}) ({len(group)})" for key, group in grouped.items() if group)
    lines += [f"- [{labels.skill}](#install-as-a-skill)", f"- [{labels.add}](#add-a-prompt)", ""]
    for key, group in grouped.items():
        if group:
            lines += [f'<a id="{key}"></a>', f"## {names[key]}", ""]
            lines.extend(render_entry(entry, labels, compact) for entry in group)
    lines += [
        '<a id="install-as-a-skill"></a>',
        f"## {labels.skill}",
        "",
        f"{labels.skill_text} [SKILL.md](SKILL.md)",
        "",
        '<a id="add-a-prompt"></a>',
        f"## {labels.add}",
        "",
        f"[{labels.issue}]({REPO}/issues/new?template=add-a-prompt.yml) · "
        f"[{labels.pull_request}]({REPO}/compare)",
        "",
        f"★ **{labels.star}**",
        "",
        f"## {labels.credits}",
        "",
        labels.credit_text,
        "",
        "[MIT](LICENSE)",
        "",
    ]
    return "\n".join(lines)


def render_all(entries):
    grouped = {category: [] for category in CATEGORIES}
    for entry in sorted(entries, key=rank):
        grouped[entry["category"]].append(entry)
    pages = {readme_path(lang): render_readme(lang, grouped, compact=False) for lang in LABELS}
    if any(len(page.encode("utf-8")) >= README_LIMIT for page in pages.values()):
        pages = {readme_path(lang): render_readme(lang, grouped, compact=True) for lang in LABELS}
        if any(len(page.encode("utf-8")) >= README_LIMIT for page in pages.values()):
            raise ValueError("README exceeds the 512 KB limit even with prompt excerpts")
    for category, title in zip(CATEGORIES, LABELS["en"].categories, strict=True):
        if grouped[category]:
            rendered = "\n".join(render_entry(entry, LABELS["en"], False, "../") for entry in grouped[category])
            pages[Path("prompts") / f"{category}.md"] = (
                f"# {title}\n\n[Back to the gallery](../README.md#{category})\n\n{rendered}"
            )
    return pages


def main():
    parser = argparse.ArgumentParser(description="Generate the localized Kling Image 4.0 galleries.")
    parser.add_argument("--check", action="store_true", help="Fail if generated Markdown is stale.")
    args = parser.parse_args()
    entries = read_local(ROOT / "data/prompts.json", None)
    if entries is None:
        parser.error("data/prompts.json is missing; run scripts/sync.py first")
    stale = []
    for name, page in render_all(entries).items():
        path = ROOT / name
        expected = page.encode("utf-8")
        if args.check:
            if not path.exists() or path.read_bytes() != expected:
                stale.append(str(name))
        else:
            write_if_changed(path, expected)
    if stale:
        print("Stale files: " + ", ".join(stale))
        return 1
    print("README and category pages are current." if args.check else "Generated README and category pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
