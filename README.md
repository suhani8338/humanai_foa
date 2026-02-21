# FOA Ingestion & Semantic Tagging Pipeline

A minimal Python pipeline that ingests Funding Opportunity Announcements (FOAs) from **Grants.gov** / **Simpler.Grants.gov**, applies rule-based semantic tags, and outputs `foa.json` + `foa.csv`.

To run: `python main.py --url "https://grants.gov/"`
Feel free to delete the output folder and regenerate the folder.

## How It Works

1. **URL routing** — the pipeline accepts any URL containing `grants.gov`. Query parameters (excluding `utm_*` tracking params) are forwarded to the Simpler.Grants.gov CSV export API.
2. **CSV download** — opportunities are fetched in bulk from `https://simpler.grants.gov/api/search/export` as a CSV file. No authentication or API key is required.
3. **Field extraction** — each row is parsed into a structured FOA record with core fields (title, agency, dates, eligibility, description, award range) and supplementary fields (status, funding categories, instruments, applicant types, contact info, etc.).
4. **Semantic tagging** — the `title`, `description`, and `eligibility` fields are scanned for keywords across four ontology categories (research domains, methods/approaches, populations, sponsor themes). Matching labels are attached as tags.
5. **Output** — results are written to `foa.json` (structured with metadata) and `foa.csv` (flat table with tag columns appended).

## Installation

```bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```bash
python main.py --url "<URL>" [--out_dir ./out] [--max_foas N]
```

| Argument | Required | Default | Description |
|----------|----------|---------|-------------|
| `--url` | Yes | — | Any URL containing `grants.gov` |
| `--out_dir` | No | `./out` | Output directory for JSON/CSV |
| `--max_foas` | No | `0` (all) | Limit number of FOAs returned |

### Supported URLs

Any URL whose domain contains `grants.gov` is accepted. Examples:

| URL | What it does |
|-----|--------------|
| `https://grants.gov/` | Fetch all grants via CSV export |
| `https://simpler.grants.gov/search?status=posted` | Fetch posted grants (query params forwarded) |
| `https://www.grants.gov/search-grants?agency=NSF` | Fetch grants filtered by agency |

### Examples

```bash
# All grants
python main.py --url "https://grants.gov/"

# First 20 opportunities
python main.py --url "https://grants.gov/" --max_foas 20
```

## Output Schema

### JSON (`foa.json`)

```json
{
  "foas": [
    {
      "foa": {
        "foa_id": "25-509",
        "title": "Emerging Mathematics in Biology",
        "agency": "U.S. National Science Foundation",
        "open_date": "2024-11-08",
        "close_date": "2026-03-02",
        "eligibility": "...",
        "description": "...",
        "award_range": "Up to $600,000",
        "source_url": "https://simpler.grants.gov/opportunity/...",
        "opportunity_status": "posted",
        "funding_categories": "Science, Technology ...",
        "funding_instruments": "Grant",
        "applicant_types": "...",
        "estimated_total_program_funding": "5000000",
        "expected_number_of_awards": "10",
        "is_cost_sharing": "false",
        "agency_contact_description": "...",
        "agency_email_address": "..."
      },
      "semantic_tags": {
        "research_domains": ["biology", "mathematics"],
        "methods_approaches": ["computational modeling"],
        "populations": ["researchers"],
        "sponsor_themes": ["basic research"]
      }
    }
  ],
  "metadata": {
    "extraction_timestamp": "2026-02-20T12:00:00",
    "version": "1.0.0",
    "total_count": 172
  }
}
```

### CSV (`foa.csv`)

Core fields are always present; extra fields appear when data comes from the CSV export:

| Field | Source | Description |
|-------|--------|-------------|
| `foa_id` | all | Opportunity number or generated hash |
| `title` | all | FOA title |
| `agency` | all | Funding agency |
| `open_date` | all | Post/open date (YYYY-MM-DD) |
| `close_date` | all | Deadline (YYYY-MM-DD) |
| `eligibility` | all | Eligibility text |
| `description` | all | Summary / synopsis |
| `award_range` | all | Dollar range string |
| `source_url` | all | Link to the opportunity |
| `opportunity_status` | export | posted / forecasted / closed / archived |
| `funding_categories` | export | Category labels |
| `funding_instruments` | export | Grant / Cooperative Agreement / … |
| `applicant_types` | export | Eligible applicant types |
| `estimated_total_program_funding` | export | Total program funding ($) |
| `expected_number_of_awards` | export | Number of awards |
| `is_cost_sharing` | export | true / false |
| `agency_contact_description` | export | Contact info |
| `agency_email_address` | export | Contact email |
| `research_domains` | tags | Semicolon-separated |
| `methods_approaches` | tags | Semicolon-separated |
| `populations` | tags | Semicolon-separated |
| `sponsor_themes` | tags | Semicolon-separated |

## Semantic Tagging Ontology

Tags are assigned by keyword matching against `title`, `description`, and `eligibility`:

| Category | Labels |
|----------|--------|
| **Research Domains** | Artificial Intelligence · Biology · Chemistry · Climate Science · Computer Science · Earth Science · Engineering · Environmental Science · Health Sciences · Mathematics · Physics · Social Sciences |
| **Methods / Approaches** | Computational Modeling · Data Analysis · Experimental · Field Research · Machine Learning · Mixed Methods · Theoretical |
| **Populations** | Children · Communities · Elderly · General Public · Researchers · Students · Underserved |
| **Sponsor Themes** | Basic Research · Capacity Building · Collaboration · Diversity Equity Inclusion · Innovation · National Security · Public Benefit · Sustainability · Technology Transfer |

## Project Structure

```
├── main.py            # Pipeline (scraping, tagging, output)
├── requirements.txt   # Python dependencies
├── README.md
└── out/               # Default output directory
    ├── foa.json
    └── foa.csv
```

## Technical Notes

- **Data source**: all data is fetched via the [Simpler.Grants.gov CSV export API](https://simpler.grants.gov/api/search/export) — no authentication required
- **URL flexibility**: any URL containing `grants.gov` is accepted; query parameters are forwarded to the export API
- **ID generation**: when no opportunity number exists, a deterministic `FOA-<hash>` ID is generated from URL + title

## Requirements

- Python 3.8+
- requests