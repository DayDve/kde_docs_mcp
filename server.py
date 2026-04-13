#!/usr/bin/env python3
"""
MCP server for KDE documentation (develop.kde.org).
Uses sitemap.xml to build the full documentation structure.
"""

import re
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests_cache
from bs4 import BeautifulSoup
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

BASE_URL = "https://develop.kde.org"
SITEMAP_URL = f"{BASE_URL}/en/sitemap.xml"
ALLOWED_DOMAINS = {"develop.kde.org", "api.kde.org"}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) KDE-Docs-MCP/1.0 (+https://invent.kde.org)"
}

# Cache: 1 hour for docs, sitemap is cached longer
_CACHE_DIR = Path(__file__).parent / ".cache"
_session = requests_cache.CachedSession(
    cache_name=str(_CACHE_DIR / "kde_docs"),
    backend="sqlite",
    expire_after=3600,  # 1 hour
    allowable_codes=[200],
)
_session.headers.update(HEADERS)

DOCS_TREE = None

server = Server("kde-docs-mcp")


def _is_allowed(url: str) -> bool:
    return urlparse(url).netloc in ALLOWED_DOMAINS


def _fetch(url: str, timeout: int = 20) -> str:
    if not _is_allowed(url):
        raise ValueError(f"Domain not allowed: {url}")
    resp = _session.get(url, timeout=timeout)
    resp.raise_for_status()
    return resp.text


def _extract_text(html: str) -> str:
    """Extract readable text from HTML, stripping navigation and noise."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["nav", "header", "footer", "script", "style", "noscript", "aside", "div.sidebar"]):
        tag.decompose()
    main = soup.find("main") or soup.find("article") or soup.find("div", class_="td-main") or soup.body
    if not main:
        return soup.get_text(separator="\n", strip=True)
    text = main.get_text(separator="\n", strip=True)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def _build_docs_tree():
    """
    Build documentation tree from sitemap.xml.
    Groups URLs by the first segment after /docs/.
    """
    global DOCS_TREE
    if DOCS_TREE is not None:
        return DOCS_TREE

    DOCS_TREE = {}

    try:
        xml_text = _fetch(SITEMAP_URL)
    except Exception as e:
        return {"_error": f"Failed to load sitemap: {e}"}

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        if not xml_text.strip().startswith("<?xml") and not xml_text.strip().startswith("<urlset"):
            xml_text = "<?xml version='1.0' encoding='UTF-8'?>\n" + xml_text
        try:
            root = ET.fromstring(xml_text)
        except ET.ParseError:
            return {"_error": "Failed to parse sitemap.xml"}

    ns = {"sitemap": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    urls = []
    for loc in root.findall(".//sitemap:loc", ns):
        if loc.text:
            full = urljoin(BASE_URL, loc.text.strip())
            urls.append(full)

    docs_urls = [u for u in urls if "/docs/" in u]

    groups = {}
    for url in docs_urls:
        path = urlparse(url).path
        if not path.startswith("/docs/"):
            continue
        rest = path[len("/docs/"):]
        parts = [p for p in rest.split("/") if p]

        if not parts:
            continue

        group = parts[0]
        if group not in groups:
            groups[group] = {}

        if len(parts) == 1:
            continue
        elif len(parts) == 2:
            subsection = parts[1]
            if subsection not in groups[group]:
                groups[group][subsection] = []
            groups[group][subsection].append({"title": subsection.replace("-", " ").title(), "url": url})
        else:
            subsection = parts[1]
            if subsection not in groups[group]:
                groups[group][subsection] = []
            page_name = parts[-1].replace("-", " ").title()
            groups[group][subsection].append({"title": page_name, "url": url})

    GROUP_NAMES = {
        "getting-started": "Getting Started",
        "features": "Libraries and Features",
        "plasma": "Plasma Extensions",
        "apps": "Application Extensions",
        "packaging": "Packaging",
        "administration": "Administration",
        "contribute": "Contributing",
    }

    for group_key, subsections in sorted(groups.items()):
        display_name = GROUP_NAMES.get(group_key, group_key.replace("-", " ").title())
        DOCS_TREE[display_name] = {"url": f"{BASE_URL}/docs/{group_key}/", "children": {}}
        for subsection_key, pages in subsections.items():
            sub_display = subsection_key.replace("-", " ").title()
            base_url = f"{BASE_URL}/docs/{group_key}/{subsection_key}/"
            DOCS_TREE[display_name]["children"][sub_display] = {
                "url": base_url,
                "pages": pages,
            }

    return DOCS_TREE


def _format_tree(tree):
    """Format documentation tree into readable text."""
    lines = []
    for group_name, group_data in tree.items():
        if group_name == "_error":
            lines.append(f"ERROR: {group_data}")
            continue
        lines.append(f"📁 {group_name}")
        if group_data.get("url"):
            lines.append(f"   {group_data['url']}")
        for child_name, child_data in group_data.get("children", {}).items():
            pages = child_data.get("pages", [])
            lines.append(f"  📂 {child_name}")
            lines.append(f"     {child_data['url']}")
            for page in pages[:5]:
                lines.append(f"    📄 {page['title']}")
            if len(pages) > 5:
                lines.append(f"    ... and {len(pages) - 5} more pages")
        lines.append("")
    return "\n".join(lines)


def _search_in_tree(tree, query, max_results=15):
    """Fast search by structure (titles, URLs)."""
    results = []
    query_lower = query.lower()

    for group_name, group_data in tree.items():
        if group_name == "_error":
            continue
        if query_lower in group_name.lower():
            results.append({
                "score": 10,
                "title": group_name,
                "url": group_data.get("url", ""),
                "context": "Section group",
            })

        for child_name, child_data in group_data.get("children", {}).items():
            score = 0
            if query_lower in child_name.lower():
                score += 10
            if query_lower in child_data.get("url", "").lower():
                score += 5
            if score > 0:
                results.append({
                    "score": score,
                    "title": child_name,
                    "url": child_data.get("url", ""),
                    "context": f"Section: {group_name}",
                })

            for page in child_data.get("pages", []):
                if query_lower in page["title"].lower() or query_lower in page["url"].lower():
                    results.append({
                        "score": score + 3,
                        "title": page["title"],
                        "url": page["url"],
                        "context": f"Page: {group_name} → {child_name}",
                    })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:max_results]


def _search_in_content(tree, query, max_results=15, max_check=200):
    """Slow search — loads pages and searches inside content."""
    results = []
    query_lower = query.lower()
    checked = 0

    all_pages = []
    for group_name, group_data in tree.items():
        if group_name == "_error":
            continue
        for child_name, child_data in group_data.get("children", {}).items():
            for page in child_data.get("pages", []):
                relevance = 0
                if query_lower in page["title"].lower():
                    relevance += 50
                if query_lower in page["url"].lower():
                    relevance += 30
                if query_lower in child_name.lower():
                    relevance += 20
                if query_lower in group_name.lower():
                    relevance += 10
                if any(query_lower.startswith(w[:4]) for w in child_name.lower().split()):
                    relevance += 5
                if any(query_lower.startswith(w[:4]) for w in group_name.lower().split()):
                    relevance += 3
                all_pages.append({
                    "page": page,
                    "group": group_name,
                    "child": child_name,
                    "relevance": relevance,
                })

    all_pages.sort(key=lambda x: x["relevance"], reverse=True)

    for item in all_pages:
        if checked >= max_check:
            break
        page = item["page"]
        try:
            html = _fetch(page["url"], timeout=10)
            text = _extract_text(html)
            if query_lower in text.lower():
                idx = text.lower().find(query_lower)
                start = max(0, idx - 100)
                end = min(len(text), idx + len(query) + 150)
                context = re.sub(r"\s+", " ", text[start:end].strip())
                results.append({
                    "score": 5 + item["relevance"],
                    "title": page["title"],
                    "url": page["url"],
                    "context": f"...{context}...",
                })
            checked += 1
        except Exception:
            continue

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:max_results]


# ─── Tools ───


@server.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="list_docs",
            description="Show the KDE documentation structure",
            inputSchema={
                "type": "object",
                "properties": {
                    "group": {
                        "type": "string",
                        "description": "Group name to detail (optional)",
                    },
                },
            },
        ),
        Tool(
            name="search_docs",
            description=(
                "Search KDE documentation. Without deep — fast search by structure. "
                "With deep — search inside page content."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query"},
                    "deep": {
                        "type": "boolean",
                        "default": False,
                        "description": "Search inside page content (slower, max 200 pages)",
                    },
                    "max_results": {"type": "integer", "default": 15},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="fetch_doc",
            description="Retrieve the contents of a documentation page",
            inputSchema={
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Page URL"},
                },
                "required": ["url"],
            },
        ),
        Tool(
            name="validate_qml",
            description="Validate QML code against Plasma 6 / Kirigami 6 / Qt 6 compatibility",
            inputSchema={
                "type": "object",
                "properties": {
                    "code": {"type": "string", "description": "QML code to validate"},
                },
                "required": ["code"],
            },
        ),
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:

    if name == "list_docs":
        tree = _build_docs_tree()
        group_filter = arguments.get("group")

        if group_filter:
            lines = []
            found = False
            for gname, gdata in tree.items():
                if group_filter.lower() in gname.lower():
                    found = True
                    lines.append(f"📁 {gname}\n   {gdata.get('url', '')}\n")
                    for cname, cdata in gdata.get("children", {}).items():
                        lines.append(f"  📂 {cname}")
                        lines.append(f"     {cdata['url']}")
                        for page in cdata.get("pages", []):
                            lines.append(f"    📄 {page['title']}")
                        lines.append("")
            if not found:
                lines = ["⚠️ Group not found. Available:\n"]
                for gname in tree:
                    if gname != "_error":
                        lines.append(f"  • {gname}")
            return [TextContent(type="text", text="\n".join(lines))]
        else:
            return [TextContent(type="text", text="📚 KDE Documentation Structure:\n\n" + _format_tree(tree))]

    elif name == "search_docs":
        query = arguments["query"]
        deep = arguments.get("deep", False)
        max_results = arguments.get("max_results", 15)

        tree = _build_docs_tree()
        if "_error" in tree and len(tree) == 1:
            return [TextContent(type="text", text=f"❌ {tree['_error']}")]

        results = _search_in_tree(tree, query, max_results)

        if deep:
            content_results = _search_in_content(tree, query, max_results, max_check=200)
            existing_urls = {r["url"] for r in results}
            for r in content_results:
                if r["url"] not in existing_urls:
                    results.append(r)
            results.sort(key=lambda r: r["score"], reverse=True)
            results = results[:max_results]

        if not results:
            return [TextContent(type="text", text=f"⚠️ No results for '{query}'")]

        lines = [f"🔎 Search results for '{query}':\n"]
        for i, r in enumerate(results, 1):
            lines.append(f"{i}. {r['title']}")
            lines.append(f"   {r['url']}")
            if "context" in r:
                lines.append(f"   {r['context']}")
            lines.append("")
        return [TextContent(type="text", text="\n".join(lines))]

    elif name == "fetch_doc":
        url = arguments["url"]
        if not _is_allowed(url):
            return [TextContent(type="text", text=f"❌ Domain not allowed: {url}")]
        try:
            html = _fetch(url)
            content = _extract_text(html)
            return [TextContent(type="text", text=f"📄 {url}\n{'─' * 60}\n\n{content}")]
        except Exception as e:
            return [TextContent(type="text", text=f"❌ Error: {e}")]

    elif name == "validate_qml":
        code = arguments["code"]
        issues = []
        recommendations = []

        imports = re.findall(r"import\s+([\w\.]+)\s+([\d\.]+)", code)
        for module, version in imports:
            if module == "QtQuick.Controls" and version.startswith("2."):
                issues.append(f"⚠️ {module} {version} → use 3.0+ for Qt6")
                recommendations.append(f"  import {module} 3.0")
            elif module == "org.kde.plasma.components" and version.startswith("2."):
                issues.append(f"⚠️ {module} {version} → deprecated in Plasma 6")
                recommendations.append("  import org.kde.plasma.components 3.0")
            elif module == "org.kde.kirigami" and version < "2.20":
                issues.append(f"⚠️ {module} {version} → use 2.20+ for Kirigami 6")
                recommendations.append(f"  import {module} 2.20")
            elif module == "QtQuick" and version.startswith("2."):
                issues.append(f"⚠️ {module} {version} → use 6.x for Qt6")
                recommendations.append(f"  import {module} 6.0")

        if not issues:
            return [TextContent(type="text", text="✅ All imports compatible with Plasma 6 / Kirigami 6 / Qt 6")]

        return [TextContent(
            type="text",
            text="🔍 Import validation:\n\n"
            + "\n".join(issues)
            + "\n\n💡 Recommendations:\n"
            + "\n".join(recommendations),
        )]

    return [TextContent(type="text", text=f"❌ Unknown tool: {name}")]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
