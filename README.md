# B2B Contact, Email, Tech Stack & Live Hiring Enricher

Turn any list of company domains into **sales-ready B2B lead records** in a single fast HTTP-only pass. Zero headless browsers, zero proxies, zero external paid API keys. MIT licensed.

- **Companion Repo (AI Readiness & `llms.txt` Auditor):** https://github.com/bgdnkor/ai-readiness-seo-auditor
- **Live Web Demo & Docs:** https://bgdnkor.github.io/ai-readiness-seo-auditor/

## What data do you get per website?
- **Ranked business emails (`bestEmail`, `emails`, `other_emails`)**: Strips obfuscation/JSON escapes, filters out placeholders and third-party regulator noise, and ranks actionable company addresses (`sales@`, `hello@`, `contact@`, `support@`) above legal/compliance addresses.
- **Validated phone numbers (`phones`)**: Extracts international and US/toll-free phone numbers from `tel:` links, Schema.org JSON-LD, and page copy, normalized to **E.164** format.
- **Social profiles (`social`)**: LinkedIn company pages, X/Twitter, Facebook, Instagram, YouTube, and GitHub (share intents filtered out).
- **Email infrastructure (`mx_domain`, `mx`, `email_provider`)**: Live DNS-over-HTTPS MX lookup identifying `google` (Google Workspace) or `microsoft` (Microsoft 365).
- **Verified tech stack (`tech`)**: Detects Shopify, Webflow, WordPress, Next.js, React, HubSpot, Stripe, Cloudflare, Vercel, Netlify, Intercom, Crisp, PostHog, Plausible, Segment, Zendesk, Squarespace, and Framer via strict script/header fingerprints.
- **Live ATS hiring signals (`ats`, `ats_slug`, `open_jobs`, `jobs`)**: Automatically discovers company career pages and queries public job board APIs for **Greenhouse, Lever, Ashby, and SmartRecruiters**.

## Verified Benchmark
- **30 SaaS/B2B domains:** `90%` (`27/30`) actionable contact rate, `142` live ATS job openings discovered, pure async HTTP + DoH.
- **130 digital agency domains:** `82%` (`107/130`) `bestEmail` coverage in under 60 seconds.

## Quickstart (CLI)

```bash
pip install -r requirements.txt
python enricher.py sample-domains.txt results.json 6
```

## MCP Server (Claude Desktop / Cursor / Windsurf)

Exposes `enrich_company` and `enrich_companies_bulk` over standard JSON-RPC 2.0 stdio:

```json
{
  "mcpServers": {
    "b2b-contact-enricher": {
      "command": "python3",
      "args": ["/path/to/b2b-contact-enricher/mcp_server.py"]
    }
  }
}
```

## n8n Workflow

Import `n8n-workflow-template.json` to enrich domain lists and filter records where `bestEmail` is found.

## Output Example

```json
{
  "domain": "linear.app",
  "ok": true,
  "bestEmail": "hello@linear.app",
  "emails": ["hello@linear.app", "support@linear.app"],
  "phones": [],
  "social": {"twitter": "https://x.com/linear", "github": "https://github.com/linear"},
  "tech": ["Cloudflare", "Next.js", "React"],
  "email_provider": "google",
  "ats": "ashby",
  "open_jobs": 31
}
```

## License
MIT
