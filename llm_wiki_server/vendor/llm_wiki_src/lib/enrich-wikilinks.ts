import { readFile, writeFile, listDirectory } from "@/commands/fs"
import { streamChat } from "./llm-client"
import { useWikiStore, type LlmConfig } from "@/stores/wiki-store"
import { buildLanguageDirective } from "./output-language"
import { normalizePath } from "@/lib/path-utils"
import type { FileNode } from "@/types/wiki"

/**
 * Lightweight post-save enrichment: ask LLM to add OKF standard markdown
 * cross-reference links to a saved wiki page.
 *
 * OKF v0.1 §5: links are standard markdown. Absolute bundle-relative paths
 * starting with `/wiki/<type>/<slug>.md` are the recommended form. The
 * legacy `[[wikilink]]` syntax is NOT OKF-compliant and MUST NOT be
 * produced here.
 *
 * DESIGN NOTE (v2): previously we asked the LLM to return the complete page
 * with [[ ]] inserted, but many models treat this as an invitation to
 * rewrite / expand the page, destroying user content. We instead ask for a
 * JSON list of (term → target) substitutions; the code does the actual
 * string replacement. This way content is byte-identical outside the
 * inserted link markdown.
 */
export async function enrichWithWikilinks(
  projectPath: string,
  filePath: string,
  llmConfig: LlmConfig,
): Promise<void> {
  const pp = normalizePath(projectPath)
  const fp = normalizePath(filePath)
  const [content, index] = await Promise.all([
    readFile(fp),
    readFile(`${pp}/wiki/index.md`).catch(() => ""),
  ])

  if (!content || !index) return

  // Build slug → type map by scanning the wiki tree once per enrich run.
  // Needed to construct OKF absolute paths /wiki/<type>/<slug>.md.
  const slugToType = await buildSlugToTypeMap(pp)

  // Ask the LLM to return a JSON list of {term, target} substitutions.
  let raw = ""

  await streamChat(
    llmConfig,
    [
      {
        role: "system",
        content: [
          "You identify which terms in a wiki page should become OKF v0.1 standard markdown links pointing to existing wiki pages.",
          "",
          buildLanguageDirective(content),
          "",
          "You will receive:",
          "  - a wiki index listing existing pages (each line roughly like `- pagename`)",
          "  - the content of ONE wiki page",
          "",
          "Return a JSON object listing which terms in the page content should be linked to which index entries.",
          "",
          "Response format (EXACTLY this JSON shape, nothing else):",
          "{",
          "  \"links\": [",
          "    { \"term\": \"exact text appearing in the content\", \"target\": \"index page name\" }",
          "  ]",
          "}",
          "",
          "Rules:",
          "- Each \"term\" MUST be a literal substring present in the page content (case-sensitive).",
          "- Each \"target\" MUST be a page listed in the wiki index (a slug, not a display title).",
          "- Include at most one entry per target (first mention).",
          "- Only include clearly-matching terms (e.g. if content mentions 'Transformer' and index has 'transformer', target='transformer' is correct).",
          "- If no terms should be linked, return `{\"links\": []}`.",
          "- Do NOT output preamble, explanations, or markdown fences — ONLY the JSON object.",
          "",
          `## Wiki Index\n${index}`,
        ].join("\n"),
      },
      {
        role: "user",
        content: `Page content:\n\n${content}`,
      },
    ],
    {
      onToken: (token) => { raw += token },
      onDone: () => {},
      onError: () => {},
    },
    undefined,
    // Small JSON-extraction task — disable thinking mode for ~5-10x
    // speedup. The prompt is precise enough that the model doesn't need
    // chain-of-thought to follow it.
    { temperature: 0.1, reasoning: { mode: "off" }, max_tokens: 4096 },
  )

  // Parse the LLM response. Be tolerant of fences / prose wrappers.
  const links = parseLinkResponse(raw)
  if (links.length === 0) return // nothing to do

  // Apply substitutions to the ORIGINAL content. The only change is the
  // inserted markdown link syntax.
  const enriched = applyLinks(content, links, slugToType)
  if (enriched === content) return

  await writeFile(fp, enriched)
  useWikiStore.getState().bumpDataVersion()
}

interface LinkEntry {
  term: string
  target: string
}

/**
 * Build a {slug → type} map by scanning every .md under <projectPath>/wiki/.
 * Skips reserved filenames (index.md, log.md, overview.md). The stem of
 * each .md file (filename without extension) is its slug. Cached per-run.
 */
async function buildSlugToTypeMap(projectPath: string): Promise<Map<string, string>> {
  const map = new Map<string, string>()
  let tree: FileNode[] = []
  try {
    tree = await listDirectory(`${projectPath}/wiki`)
  } catch {
    return map
  }
  const all = flattenMd(tree)
  for (const file of all) {
    if (file.name === "index.md" || file.name === "log.md" || file.name === "overview.md") continue
    const stem = file.name.replace(/\.md$/i, "")
    let type = "concept"
    try {
      const text = await readFile(file.path)
      const m = text.match(/^type:\s*(.+?)\s*$/m)
      if (m && m[1]) {
        const v = m[1].replace(/^["']|["']$/g, "").trim()
        if (v) type = v
      }
    } catch {
      // ignore — fall back to "concept"
    }
    map.set(stem, type)
  }
  return map
}

function flattenMd(nodes: FileNode[]): FileNode[] {
  const out: FileNode[] = []
  function walk(list: FileNode[]) {
    for (const n of list) {
      if (n.type === "file" && n.name.endsWith(".md")) out.push(n)
      if (n.children && n.children.length > 0) walk(n.children)
    }
  }
  walk(nodes)
  return out
}

function parseLinkResponse(raw: string): LinkEntry[] {
  if (!raw.trim()) return []
  // Extract the first balanced {...}
  let text = raw.trim()
  text = text.replace(/^```(?:json)?\s*/i, "").replace(/\s*```\s*$/i, "")
  const start = text.indexOf("{")
  if (start === -1) return []

  let depth = 0
  let inStr = false
  let escape = false
  let end = -1
  for (let i = start; i < text.length; i++) {
    const ch = text[i]
    if (escape) { escape = false; continue }
    if (ch === "\\" && inStr) { escape = true; continue }
    if (ch === '"') { inStr = !inStr; continue }
    if (inStr) continue
    if (ch === "{") depth++
    else if (ch === "}") {
      depth--
      if (depth === 0) { end = i; break }
    }
  }
  if (end === -1) return []

  try {
    const parsed = JSON.parse(text.slice(start, end + 1)) as { links?: unknown }
    if (!parsed || !Array.isArray(parsed.links)) return []
    const result: LinkEntry[] = []
    for (const item of parsed.links) {
      if (
        item &&
        typeof item === "object" &&
        typeof (item as LinkEntry).term === "string" &&
        typeof (item as LinkEntry).target === "string" &&
        (item as LinkEntry).term.length > 0 &&
        (item as LinkEntry).target.length > 0
      ) {
        result.push({
          term: (item as LinkEntry).term,
          target: (item as LinkEntry).target,
        })
      }
    }
    return result
  } catch {
    return []
  }
}

/**
 * For each {term, target}, replace the FIRST literal occurrence of `term`
 * in content (outside of frontmatter and existing link markdown) with an
 * OKF standard markdown link `[term](/wiki/<type>/<target>.md)`. Skip
 * terms that don't appear as a literal substring or are already linked.
 *
 * If the target slug is not in slugToType (page may have been deleted or
 * is reserved), fall back to type "concept" — this is rare and the link
 * still resolves through the wiki's file lookup.
 */
function applyLinks(
  content: string,
  links: LinkEntry[],
  slugToType: Map<string, string>,
): string {
  // Split off YAML frontmatter so we don't touch it
  const fmEnd = content.startsWith("---\n") ? content.indexOf("\n---\n", 3) : -1
  const frontmatter = fmEnd > 0 ? content.slice(0, fmEnd + 5) : ""
  let body = fmEnd > 0 ? content.slice(fmEnd + 5) : content

  // Track what we've already linked so we don't double-link
  const linkedTargets = new Set<string>()

  for (const { term, target } of links) {
    if (linkedTargets.has(target.toLowerCase())) continue
    if (!term || !target) continue

    // Find first literal occurrence NOT already inside a markdown link
    const idx = findUnlinkedOccurrence(body, term)
    if (idx === -1) continue

    const targetType = slugToType.get(target) ?? "concept"
    const href = `/wiki/${targetType}/${target}.md`
    const replacement = `[${term}](${href})`
    body = body.slice(0, idx) + replacement + body.slice(idx + term.length)
    linkedTargets.add(target.toLowerCase())
  }

  return frontmatter + body
}

/**
 * Find the first occurrence of `term` in text that isn't already part of a
 * markdown link. Detects both legacy `[[term...` and OKF `[text](path)`
 * forms so neither gets double-wrapped.
 */
function findUnlinkedOccurrence(text: string, term: string): number {
  let searchFrom = 0
  while (searchFrom < text.length) {
    const idx = text.indexOf(term, searchFrom)
    if (idx === -1) return -1
    // Look at the small window before the term to detect existing link openers.
    const windowStart = Math.max(0, idx - 32)
    const window = text.slice(windowStart, idx)
    // Legacy [[wikilink]] opener
    if (window.endsWith("[[")) {
      searchFrom = idx + term.length
      continue
    }
    // OKF markdown link opener — `[display](path)` or just `[`
    // If the term sits inside an unclosed `[...]` bracket, skip it.
    const lastOpen = window.lastIndexOf("[")
    const lastClose = window.lastIndexOf("]")
    if (lastOpen > lastClose) {
      searchFrom = idx + term.length
      continue
    }
    return idx
  }
  return -1
}
