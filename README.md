# B2B Contact, Email, Tech Stack & Live Hiring Enricher

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-bgdnkor-b2b-contact-enricher-2d9d267d/badge.svg)](https://www.tensorblock.co/mcp/servers/github-bgdnkor-b2b-contact-enricher-2d9d267d)

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![MCP Server](https://img.shields.io/badge/MCP-stdio%20%7C%20OCI-purple.svg)](#mcp-server-claude-desktop--cursor--windsurf)
[![x402 v2 Base USDC](https://img.shields.io/badge/x402%20v2-Base%20USDC%20%240.02%2Fcall-0052FF.svg)](#hosted-x402-v2-micro-api-base-mainnet-usdc--zero-signup-zero-kyc)

Turn any list of company domains into **sales-ready B2B lead records** in a single fast HTTP-only pass. Zero headless browsers, zero proxies, zero external paid API keys. MIT licensed.

- **Companion Repo (AI Readiness & `llms.txt` Auditor):** https://github.com/bgdnkor/ai-readiness-seo-auditor
- **Live Web Demo, x402 API Endpoint & Docs:** https://bgdnkor.github.io/ai-readiness-seo-auditor/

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

## MCP Server (Claude Desktop / Cursor / Windsurf)

Exposes 2 tools over standard JSON-RPC 2.0 `stdio`:
- `enrich_company(domain)` — single-company email, phone, social, MX, tech stack & live ATS job enrichment
- `enrich_companies_bulk(domains, maxConcurrency)` — concurrent bulk enrichment up to 50 company domains

### Option A: Docker / OCI (zero Python setup)
```json
{
  "mcpServers": {
    "b2b-contact-enricher": {
      "command": "docker",
      "args": ["run", "-i", "--rm", "ghcr.io/bgdnkor/b2b-contact-enricher:1.0.0"]
    }
  }
}
```

### Option B: Local Python
```bash
git clone https://github.com/bgdnkor/b2b-contact-enricher.git
cd b2b-contact-enricher
pip install -r requirements.txt
```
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

## Glama MCP Server Listing

You can browse this server's tools, inspect its quality checks, and test it online using [Glama MCP Inspector](https://glama.ai/mcp/inspector) on its [Glama MCP Server listing](https://glama.ai/mcp/servers/@bgdnkor/b2b-contact-enricher):

[![b2b-contact-enricher MCP server](https://glama.ai/mcp/servers/@bgdnkor/b2b-contact-enricher/badges/card.svg)](https://glama.ai/mcp/servers/@bgdnkor/b2b-contact-enricher)

## Hosted x402 v2 Micro-API (Base Mainnet USDC — Zero Signup, Zero KYC)

Want to call B2B enrichment directly from an AI agent or HTTP client with pay-per-call micro-payments? Our hosted **x402 v2** API (`exact` / EIP-3009 USDC on Base Mainnet `eip155:8453`, PayAI facilitator) requires **no accounts, no API keys, and no KYC**:

| Endpoint | Price (Base USDC) | What it returns |
|---|---:|---|
| `POST /api/x402/enrich` | `$0.020` | Ranked B2B emails, E.164 phones, MX, tech stack & live ATS jobs |
| `POST /api/x402/intel` | `$0.025` | Combined B2B enrichment + AI Readiness / `llms.txt` audit |
| `POST /api/x402/audit` | `$0.010` | AI Readiness, `llms.txt` quality, AI bot matrix & SEO audit |
| `POST /api/x402/markdown` | `$0.005` | Clean LLM-ready Markdown extracted from any public URL |
| `POST /api/x402/bulk-audit` | `$0.250` | Bulk audit + enrich up to 50 domains in one request |

See the live API URL, OpenAPI 3.1 schema (`GET /openapi.json`), and interactive demo at **[bgdnkor.github.io/ai-readiness-seo-auditor](https://bgdnkor.github.io/ai-readiness-seo-auditor/)**.

## Quickstart (CLI)

```bash
pip install -r requirements.txt
python enricher.py sample-domains.txt results.json 6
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
