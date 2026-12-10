# R_01: News Assignment Service Using Similarity Percentile Intervals

Deployment ID: `R_01_LowU_P90_100__HighU_P70_80`.

The service returns **four normal articles, four low-unexpectedness articles and four high-unexpectedness articles: 12 articles in total**. Qualtrics assigns participants to eight experimental groups and presents six articles per participant. The backend does not receive group or usage-context parameters.

Candidates were selected offline using similarity percentiles: **90 <= p <= 100 for low unexpectedness** and **70 <= p < 80 for high unexpectedness**. The online service does not recalculate embeddings, similarity scores or percentiles, and does not call a scoring API. These intervals are starting values for pretest calibration, not evidence that perceived unexpectedness or personal value has been validated.

All repository documentation, code comments, configuration notes, field descriptions and error messages are in English. This revised package requires a new upload and deployment; online checks of an earlier version do not validate this version online.

## Package contents

Upload these **10 files** directly to the repository root, including both dotfiles.

| File | Purpose |
|---|---|
| `app.py` | Flask endpoints, validation and article assignment |
| `config.json` | Deployment identity, topic codes, workbook filename and selection metadata |
| `R_Interval_Candidates_LowU_P90_100_HighU_P70_80.xlsx` | Fixed candidate workbook, read-only at runtime |
| `manifest.json` | Workbook checksum, sheet names, columns, counts and provenance |
| `requirements.txt` | Pinned direct dependencies; Gunicorn is excluded on Windows |
| `railpack.json` | Production startup command for Railpack |
| `.python-version` | Python 3.13 series |
| `qualtrics_fields.tsv` | All 57 successful response fields and English descriptions |
| `.gitignore` | Excludes caches, temporary files and local environment files |
| `README.md` | Deployment instructions and API contract |

## Materials and eligibility

A is the preferred topic. B is a different topic that the participant rarely reads. Both usage contexts share the same pools and rules.

| Worksheet | Articles | Eligibility |
|---|---:|---|
| `Normal` | 80 | `Primary Topic = A`; `Cross-Topic` is empty |
| `LowUnexpectedness` | 180 | `Primary Topic = B`; `Cross-Topic = A` |
| `HighUnexpectedness` | 180 | `Primary Topic = B`; `Cross-Topic = A` |

All worksheets have the same columns:

```text
Article ID
Primary Topic
Cross-Topic
Title
Article Text
R_Politics
R_Entertainment
R_Technology
R_Sports
```

The filename abbreviations `LowU` and `HighU` mean low and high unexpectedness. Columns are accessed by name. Additional columns must agree with the manifest and are not used for online selection.

Startup checks the workbook checksum, sheet and column names and order, topic values, unique IDs, finite similarity values and supply for every profile. All 28 normal or target subpools must contain at least four articles. Inconsistent materials stop startup. The service does not relax eligibility, change conditions or return fewer articles. R values are checked for integrity, not used to rerank candidates online.

## Request API

Send `POST /generate-recommendation` with `Content-Type: application/json`.

| Required parameter | Qualtrics body value type | Meaning |
|---|---|---|
| `preferred` | Number | Preferred topic A |
| `rarely_read` | Number | Rarely read topic B |
| `participant_id` | String | Identifier stable within a response and unique across responses |

| Code | Topic |
|---|---|
| 1 | Politics |
| 2 | Sports |
| 3 | Entertainment |
| 4 | Technology |

Integer codes, matching numeric strings and integral numeric values such as `1.0` are accepted. Blank values, fractional codes, booleans, multiple selections, out-of-range values and unresolved piped text are rejected. A and B must differ. The legacy parameter `non_preferred` produces an explicit error.

`participant_id` accepts 1-128 letters, digits, underscores, dots, colons or hyphens. Use a stable response identifier such as the current Qualtrics `ResponseID`, rather than a name or email address. Do not share one identifier across participants or regenerate it on refresh.

Example: preferred Politics, rarely read Technology. This identifier is for testing only.

```json
{
  "preferred": 1,
  "rarely_read": 4,
  "participant_id": "R01_TEST_001"
}
```

Replacing the topic values with `"1"` and `"4"` while preserving the identifier must produce the same successful response.

## Assignment and retries

The participant identifier, normalized A/B codes, deployment ID, workbook checksum and selection-method identifier determine a SHA256 seed. Each eligible article ID receives a deterministic hash rank; four articles are returned from each category in that order. This is reproducible pseudorandom sampling without replacement within an assignment. It does not rank articles by similarity or original row order. Different participants may receive the same articles, and exact exposure balancing is not guaranteed.

Identical inputs and configuration produce the same articles, positions and `Assignment_ID`, including retries, concurrent requests, process restarts and multiple workers. Positions 1 and 2 do not mean the two most similar articles.

There is no server-side database of first assignments. Changing the profile, identifier, workbook, deployment or selection method can change the result. Qualtrics must save the first successful result and preserve its configuration during reading. It must also save the **six articles actually displayed and their presentation order**; the 12 returned articles do not establish which six were shown. A new ResponseID is treated as a new assignment.

IDs are unique within each assignment. Review of whether different articles cover the same event remains incomplete; unique IDs do not establish event-level deduplication.

## Successful response fields

The response is a flat JSON object containing **48 article fields and nine metadata fields**.

| Category | Field stems |
|---|---|
| Normal | `Prefer_Article1` through `Prefer_Article4` |
| Low unexpectedness | `LowUnexpectedness_Article1` through `LowUnexpectedness_Article4` |
| High unexpectedness | `HighUnexpectedness_Article1` through `HighUnexpectedness_Article4` |

Each stem has four suffixes: `_ID`, `_Title`, `_Text` and `_Topic`. For example:

```text
LowUnexpectedness_Article1_ID
LowUnexpectedness_Article1_Title
LowUnexpectedness_Article1_Text
LowUnexpectedness_Article1_Topic
```

| Metadata field | Meaning or expected value |
|---|---|
| `Status` | `ok` for success |
| `Deployment_ID` | `R_01_LowU_P90_100__HighU_P70_80` |
| `Pool_SHA256` | SHA256 checksum of the deployed workbook |
| `Assignment_ID` | Reproducible identifier for the ordered assignment of 12 articles |
| `Preferred_Code` | Parsed code for A |
| `Preferred_Topic` | Canonical name of A |
| `Rarely_Read_Code` | Parsed code for B |
| `Rarely_Read_Topic` | Canonical name of B |
| `Returned_Count` | `12` |

`Text` preserves the full `Article Text`; the service does not summarize it again. `Topic` preserves `Primary Topic`, including B for target articles. The API does not return `Picture`, `Summary` or `Today`. The reading interface handles author and date display separately. Insert titles and text safely as plain text; do not display similarity scores or condition labels to participants.

The complete 57-field mapping is in `qualtrics_fields.tsv`, with columns `Qualtrics_Field`, `JSON_Field`, `Meaning_EN` and `JSON_Value_Type`. `Meaning_EN` is an English documentation column, not an API response field.

## Eight-group article mapping

N1-N4 refer to `Prefer_Article1` through `Prefer_Article4`; L1-L4 refer to `LowUnexpectedness_Article1` through `LowUnexpectedness_Article4`; H1-H4 refer to `HighUnexpectedness_Article1` through `HighUnexpectedness_Article4`.

| Group | Context | Unexpectedness | Serendipitous proportion | Six articles |
|---|---|---|---|---|
| G1 | Hedonic | Low | Low: 2/6 | N1, N2, N3, N4, L1, L2 |
| G2 | Hedonic | Low | High: 4/6 | N1, N2, L1, L2, L3, L4 |
| G3 | Hedonic | High | Low: 2/6 | N1, N2, N3, N4, H1, H2 |
| G4 | Hedonic | High | High: 4/6 | N1, N2, H1, H2, H3, H4 |
| G5 | Utilitarian | Low | Low: 2/6 | N1, N2, N3, N4, L1, L2 |
| G6 | Utilitarian | Low | High: 4/6 | N1, N2, L1, L2, L3, L4 |
| G7 | Utilitarian | High | Low: 2/6 | N1, N2, N3, N4, H1, H2 |
| G8 | Utilitarian | High | High: 4/6 | N1, N2, H1, H2, H3, H4 |

The table defines article membership. Qualtrics implements the agreed presentation order and records the actual order. Condition prefixes are internal identifiers.

During reading, each article requires at least 20 seconds before manual continuation, with no automatic advance, upper time limit or evaluation question. Outcomes and manipulation checks follow all six articles. Article-level unexpectedness checks redisplay the same six articles in their original reading order, with expandable text. These are Qualtrics responsibilities; the backend does not manage reading pages, timing or questionnaire items.

## GitHub and Railway deployment

Use a repository name beginning with `Serendipity_Configuration`, such as `Serendipity_Configuration_R_01`. A short Railway service name such as `serendipity-r01` can be used; configuration identity is recorded in the package and API response.

1. Upload the **10 files inside this folder** to the repository root, not the enclosing folder or the research project. Confirm both dotfiles are present. If an upload omits one, create it using its exact local name and content.
2. Connect the repository to an independent Railway service using Railpack. Check any service-level Start Command override against `railpack.json`. No scoring key, scoring script, database or persistent volume is required.
3. Use the production command below. Railway supplies `PORT`. Gunicorn runs on Linux; Windows checks use the Flask test client or `python -B app.py` and do not establish that the production deployment works.

   ```sh
   gunicorn --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60 app:app
   ```

4. Check `GET /health`. The Railway Healthcheck Path can be `/health`. Expected output:

   ```json
   {
     "Status": "ready",
     "Deployment_ID": "R_01_LowU_P90_100__HighU_P70_80",
     "Pool_SHA256": "6362c4d044a8ab040feeaee9d076c6de9bce50af0e9ecc35f4f57d8d907c4ca7",
     "Normal_Count": 80,
     "LowUnexpectedness_Count": 180,
     "HighUnexpectedness_Count": 180
   }
   ```

5. Copy the new public HTTPS domain and append `/generate-recommendation`. Do not reuse the address of a deleted service. Opening this POST endpoint in the browser address bar sends GET and returns 405; use a POST request to test recommendations.

The application resolves the workbook relative to its own directory, without accessing the local research drive. Dependencies and the Python series remain pinned. Do not switch versions or pools during an active response.

## Postman and Qualtrics checks

First test Railway independently: create a Postman HTTP request with method `POST`, enter the new endpoint, select **Body > raw > JSON**, and send the example above with `Content-Type: application/json`. Expect HTTP 200, `Status=ok`, `Returned_Count=12`, the current deployment ID and all 57 fields. For that example, normal articles have topic Politics and target articles have topic Technology. Repeat the request and then use numeric strings; responses must match. Check the other valid A/B combinations. A=B must return HTTP 400 with `SAME_TOPICS` and no article fields.

Then configure Qualtrics:

1. Place the Web Service after both profile answers have been submitted. Use `POST` and JSON body parameters.
2. Generate `preferred` and `rarely_read` from the actual questions using **Piped Text > Selected Choices Recode**. Do not reuse historical QIDs or infer codes from option positions. Both questions must use the four-code mapping above.
3. Supply the actual stable `ResponseID` as `participant_id` through Embedded Data. Verify that it resolves and stays unchanged across pages and retries. Do not insert a shared fixed value or generate a new ID when the reference is missing.
4. Test fixed numbers, then numeric strings, then dynamic references in a complete survey Preview. A standalone editor test may not have the current answers.
5. Save all 57 returned fields as Embedded Data using `qualtrics_fields.tsv`; keep field names identical on both sides. Leave **Fire and Forget unchecked**.
6. Update the 16 low-unexpectedness and 16 high-unexpectedness mappings and all reading-page references to the new names. The three inputs and normal-article fields remain unchanged; updating only the URL is insufficient when migrating from the previous category names.
7. Require `Status=ok` and `Returned_Count=12` before reading. Save the profile, deployment and assignment identifiers and article IDs. Start timers only after content is ready. Handle failures as technical errors rather than displaying blanks or changing groups.
8. Check all 12 valid profiles and eight group mappings. Record the six displayed articles and order, and reuse them for the posttest without drawing a new assignment.

## Error responses

Errors use appropriate HTTP status codes and contain three fields:

```json
{
  "Status": "error",
  "Error_Code": "SAME_TOPICS",
  "Error_Message": "preferred and rarely_read must be different."
}
```

Error messages are English only; the additional Chinese message field has been removed. Successful responses retain their 57 fields. Errors do not contain article fields.

| Error code | Meaning |
|---|---|
| `MISSING_PARAMETER` | Required parameter missing |
| `LEGACY_PARAMETER` | Request uses `non_preferred` |
| `INVALID_TOPIC_CODE` | Invalid topic code |
| `UNRESOLVED_REFERENCE` | Unresolved topic piped text |
| `SAME_TOPICS` | A and B are identical |
| `INVALID_PARTICIPANT_ID` | Invalid, empty or unresolved response identifier |
| `INVALID_JSON_OBJECT` | JSON body is not an object |
| `MALFORMED_JSON` | Invalid JSON syntax |
| `JSON_REQUIRED` | Incorrect content type |
| `UNEXPECTED_PARAMETER` | Unsupported parameter |
| `HTTP_404`, `HTTP_405`, `HTTP_413` | Unknown path, incorrect method or excessive request size |

## Revision and validation status

The December 10 naming revision changed the workbook filename, two sheet names, configuration identifiers, response prefixes and documentation. All 440 articles retained their IDs, topics, titles, text, scores, membership and row order. Only two names in `xl/workbook.xml` changed inside the workbook. Source materials were not edited; manifest provenance paths retain the actual source filenames.

Those naming changes altered the assignment seed, so the same identifier can receive different articles across the old and renamed deployments. Repeated inputs within the current version remain stable. The subsequent English-only revision leaves the workbook, deployment ID, successful response fields and assignment method unchanged.

On December 10, all 12 local validation tests passed. Coverage included 12 valid profiles, 96 six-article group combinations, 52 invalid requests, 14 material or configuration failures, 40 concurrent requests, independent processes and copied deployment folders, and three local HTTP requests. All 12 successful profile responses and the health response were identical before and after the English-only revision. The workbook remained byte-identical, and an editable copy was saved and reopened successfully. Documentation, source text, metadata and worksheet content were checked for remaining Chinese text; standard Office fallback-font identifiers were preserved as workbook theme metadata. The temporary local HTTP server was stopped after testing.

Validation record in the research project: `90_Workspace/logs/Railway_Deployments/R_01_English_Validation_20261210.json`. The validation script is `90_Workspace/scripts/Railway_Deployments/validate_r01.py`; neither is needed for deployment.

Local validation does not establish that this revised package has been uploaded, deployed on Railway or connected to live Qualtrics. Actual references, identifiers, requests, rendering and saved responses require end-to-end testing. Event review and perceptual manipulation validation remain incomplete.

Keep `R_01` for this parameter setting. A scientific parameter change requires a separately identified setting such as `R_02`, an offline-generated candidate workbook and verified metadata. Editing interval values in `config.json` alone does not create a new pool. The workbook remains editable; changes require material review and an updated manifest before startup.

Development scripts, backups and local logs remain in the research project's `90_Workspace` directory and are not deployment dependencies.

## Documentation references

- [Railpack configuration](https://railpack.com/config/file/): Configuration file and startup command.
- [Railpack Python support](https://railpack.com/languages/python): Python version and dependencies.
- [Railway Flask deployment](https://railway.com/guides/flask): GitHub deployment and Gunicorn.
- [Qualtrics Web Service](https://www.qualtrics.com/support/survey-platform/survey-module/survey-flow/advanced-elements/web-service/): Parameters, returned fields and Fire and Forget.
- [Qualtrics Piped Text](https://www.qualtrics.com/support/survey-platform/survey-module/editing-questions/piped-text/piped-text-overview/): References to actual survey questions.
- [Qualtrics Embedded Data](https://www.qualtrics.com/support/survey-platform/survey-module/survey-flow/standard-elements/embedded-data/): ResponseID and other embedded fields.
