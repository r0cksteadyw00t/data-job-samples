# Column list for the hiring-thread table

One row per job post (one top-level comment) in a public monthly hiring thread. The real table has 207 rows and is not published here; example_rows.csv holds ten rows made from invented posts with the same columns.
The CSV is UTF-8 with a byte-order mark so a spreadsheet program opens accents correctly. The workbook has one sheet with the same columns and a frozen header row.
Empty means the post did not say, or the rule could not find it. Nothing is guessed to fill a gap. Email addresses are never stored.

| column | type | meaning and rule |
|---|---|---|
| item_id | number | The post's id on the source site. Unique per row. (In example_rows.csv it is the number of the invented post.) |
| posted_utc | text, ISO 8601 UTC | Time the post was made, from the source's own timestamp. |
| company | text | First segment of the post's header line, cleaned (link removed, "(YC W21)" tag moved to yc_batch). Empty when the header names no company or the segment is longer than 60 characters. |
| yc_batch | text | Accelerator batch tag if written in the header, for example W21. |
| role_titles | text | Job titles from the header line, separated by "; ". A list of three or more comma-separated titles, or two titles that both contain a job word, is split. A title with one comma ("Software Engineer, Platform") stays whole. When the header names no role, a list under a heading such as "Open roles:" in the body is read (title before the first bracket, colon or dash). A seniority-only segment ("Sr-Staff") is not a role. Roles in a body without such a heading are not read. |
| role_count | number | Number of titles in role_titles. |
| location_raw | text | The header segments that name a place or a work arrangement, as written, joined by " ; ". Segments over 120 characters are cut. |
| cities | text | Cities found in location_raw from a fixed list of about 190 cities, written in one standard spelling, separated by "; ". |
| countries | text | Countries named, or implied by a listed city or a "City, ST" US state code, in one standard spelling. |
| region_scope | text | Wider areas named: worldwide, EU, Europe, North America, LATAM, APAC. |
| remote | yes / no / hybrid / unstated | yes: remote is offered. no: on-site or in-office only, or "not remote". hybrid: the word hybrid, "remote or on-site", or a stated number of office days. unstated: the first 600 characters say nothing either way. Text in square brackets that is an unfilled template ("[Location / Remote Policy]") is ignored. The header is read first, then the opening of the body. |
| employment_type | text | full_time, part_time, contract, internship, joined by "+", from words in the header. |
| salary_min | whole number | Lowest pay figure, converted to a yearly amount in the currency shown. Hourly figures are multiplied by 2,080, monthly by 12. Empty when only a ceiling is stated ("up to"). |
| salary_max | whole number | Highest pay figure, yearly, same rules. When a post lists several pay ranges (for example one per role), salary_min is the lowest minimum and salary_max the highest maximum, in the one currency used. Equal to salary_min when one figure is given. |
| salary_currency | text | ISO code: USD, EUR, GBP, CAD, AUD, JPY, INR and so on. No conversion between currencies is done. |
| salary_period | text | Period the post used: year, month or hour. |
| salary_currency_assumed | yes / no | yes when the post used a bare "$" with no code, which is read as USD. |
| technologies | text | Technology names found anywhere in the post from a fixed list of about 60, in one standard spelling, joined by "; ". Addresses and links are ignored. A list can miss a technology that is not on it. |
| contact_type | text | How to apply, never the address itself: email, apply_link (a link whose address contains words such as apply, careers or jobs, or is a known form site, or a link written right after the word "apply"), website_link (any other link). An email on a "Questions:" line is not counted when an apply link exists, hn_reply (asks for a reply on the site), none. Joined by "+". |
| header_format | text | pipe (segments separated by "|"), dash (separated by spaced dashes) or free (anything else). Free-form posts carry less data. |
| source_url | text | Link to the post on the source site, for checking any row. (In example_rows.csv it names the invented post.) |

## Rows left out, and why
Deleted or dead posts, replies that are not job posts (people seeking work, closed-position notices, chat), and exact repeats. Counts are kept in the run record.
