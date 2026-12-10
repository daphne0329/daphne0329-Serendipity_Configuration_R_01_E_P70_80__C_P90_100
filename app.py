"""Allocate 12 news articles from a fixed workbook without scoring or assigning groups."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass
from pathlib import Path

from flask import Flask, jsonify, request
from openpyxl import load_workbook
from werkzeug.exceptions import BadRequest, HTTPException


BASE_DIR = Path(__file__).resolve().parent
TOPICS = {1: "Politics", 2: "Sports", 3: "Entertainment", 4: "Technology"}
CATEGORIES = (("Normal", "Prefer"), ("LowUnexpectedness", "LowUnexpectedness"), ("HighUnexpectedness", "HighUnexpectedness"))
REQUIRED_COLUMNS = (
    "Article ID", "Primary Topic", "Cross-Topic", "Title", "Article Text",
    "R_Politics", "R_Entertainment", "R_Technology", "R_Sports",
)
SELECTION_METHOD = "sha256_order_without_replacement_v1"


class MaterialError(RuntimeError):
    """Stop startup if materials or configuration are inconsistent."""


class InputError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


@dataclass(frozen=True)
class Article:
    article_id: str
    primary_topic: str
    cross_topic: str
    title: str
    text: str


@dataclass(frozen=True)
class Materials:
    deployment_id: str
    workbook_sha256: str
    pools: dict
    counts: dict


def read_object(path: Path) -> dict:
    with path.open(encoding="utf-8-sig") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise MaterialError(f"Configuration must be a JSON object: {path.name}")
    return value


def load_materials(base_dir: Path) -> Materials:
    config = read_object(base_dir / "config.json")
    manifest = read_object(base_dir / "manifest.json")
    deployment_id = config.get("deployment_id")
    if not isinstance(deployment_id, str) or not re.fullmatch(r"[A-Za-z0-9_\-]{1,100}", deployment_id):
        raise MaterialError("deployment_id is missing or invalid")
    if config.get("topic_codes") != {str(k): v for k, v in TOPICS.items()}:
        raise MaterialError("Topic codes must be 1=Politics, 2=Sports, 3=Entertainment, 4=Technology")
    if config.get("return_counts") != {name: 4 for name, _ in CATEGORIES}:
        raise MaterialError("This API requires four articles from each of the three categories")
    if config.get("selection_method") != SELECTION_METHOD:
        raise MaterialError("The configured selection method does not match the code")
    if manifest.get("selection_method") != SELECTION_METHOD:
        raise MaterialError("The selection method in manifest does not match the code")
    for key in ("deployment_id", "scheme", "candidate_config_id"):
        if not config.get(key) or config.get(key) != manifest.get(key):
            raise MaterialError(f"Configuration and manifest disagree: {key}")
    if config.get("offline_selection") != manifest.get("offline_selection"):
        raise MaterialError("Offline selection metadata does not match manifest")
    filename = config.get("pool_file")
    if not isinstance(filename, str) or not filename or any(c in filename for c in "/\\:"):
        raise MaterialError("pool_file must be an Excel filename within the deployment package")
    if filename != manifest.get("workbook_filename"):
        raise MaterialError("The workbook filename does not match manifest")
    workbook_path = base_dir / filename
    actual_sha = hashlib.sha256(workbook_path.read_bytes()).hexdigest()
    if actual_sha != manifest.get("workbook_sha256"):
        raise MaterialError("The workbook checksum does not match manifest; verify the materials before replacing them")

    pools, counts, seen_ids = {}, {}, set()
    workbook = load_workbook(workbook_path, read_only=True, data_only=False)
    try:
        expected_sheets = [name for name, _ in CATEGORIES]
        if set(workbook.sheetnames) != set(expected_sheets):
            raise MaterialError("Worksheets must be Normal, LowUnexpectedness and HighUnexpectedness")
        if workbook.sheetnames != manifest.get("sheets"):
            raise MaterialError("Worksheet names or order do not match manifest")
        for sheet_name, _ in CATEGORIES:
            sheet = workbook[sheet_name]
            rows = sheet.iter_rows(values_only=True)
            columns = list(next(rows, ()))
            if len(set(columns)) != len(columns) or not all(isinstance(c, str) for c in columns):
                raise MaterialError(f"{sheet_name} contains blank or duplicate column names")
            if not set(REQUIRED_COLUMNS).issubset(columns):
                raise MaterialError(f"{sheet_name} is missing required columns: {sorted(set(REQUIRED_COLUMNS) - set(columns))}")
            if columns != manifest.get("columns", {}).get(sheet_name):
                raise MaterialError(f"Column names or order in {sheet_name} do not match manifest")
            counts[sheet_name] = 0
            for row_number, values in enumerate(rows, 2):
                if all(value is None for value in values):
                    continue
                row = dict(zip(columns, values))
                for column in ("Article ID", "Primary Topic", "Title", "Article Text"):
                    value = row[column]
                    if not isinstance(value, str) or not value.strip() or value.startswith("="):
                        raise MaterialError(f"Invalid {column} in {sheet_name}, row {row_number}")
                article_id = row["Article ID"]
                if article_id != article_id.strip() or article_id in seen_ids:
                    raise MaterialError(f"Duplicate article ID or surrounding whitespace: {article_id}")
                seen_ids.add(article_id)
                primary = row["Primary Topic"]
                cross = row["Cross-Topic"]
                if cross is None or (isinstance(cross, str) and not cross.strip()):
                    cross = ""
                if primary not in TOPICS.values():
                    raise MaterialError(f"Invalid primary topic in {sheet_name}, row {row_number}")
                if sheet_name == "Normal":
                    if cross != "":
                        raise MaterialError("Normal contains an article with a non-empty Cross-Topic")
                    key = (sheet_name, primary, "")
                else:
                    if cross not in TOPICS.values() or cross == primary:
                        raise MaterialError(f"Invalid Primary Topic and Cross-Topic combination in {sheet_name}")
                    key = (sheet_name, cross, primary)
                for column in REQUIRED_COLUMNS[5:]:
                    value = row[column]
                    if type(value) not in (int, float) or not math.isfinite(value) or not -1 <= value <= 1:
                        raise MaterialError(f"Invalid {column} in {sheet_name}, row {row_number}")
                pools.setdefault(key, []).append(Article(article_id, primary, cross, row["Title"], row["Article Text"]))
                counts[sheet_name] += 1
    finally:
        workbook.close()

    if counts != manifest.get("counts"):
        raise MaterialError("Worksheet article counts do not match manifest")
    for preferred in TOPICS.values():
        if len(pools.get(("Normal", preferred, ""), ())) < 4:
            raise MaterialError(f"The normal pool for {preferred} contains fewer than four articles")
        for rarely_read in TOPICS.values():
            if preferred == rarely_read:
                continue
            for sheet_name in ("LowUnexpectedness", "HighUnexpectedness"):
                if len(pools.get((sheet_name, preferred, rarely_read), ())) < 4:
                    raise MaterialError(f"{sheet_name} contains fewer than four articles for A={preferred}, B={rarely_read}")
    return Materials(deployment_id, actual_sha, {key: tuple(value) for key, value in pools.items()}, counts)


def parse_topic(value, field: str) -> int:
    if isinstance(value, str):
        value = value.strip()
        if "${" in value or "{{" in value:
            raise InputError("UNRESOLVED_REFERENCE", f"{field} contains unresolved piped text.")
        if re.fullmatch(r"[1-4]", value):
            return int(value)
    elif type(value) is int and value in TOPICS:
        return value
    elif type(value) is float and math.isfinite(value) and value.is_integer() and value in TOPICS:
        return int(value)
    raise InputError("INVALID_TOPIC_CODE", f"{field} must be a whole-number topic code from 1 to 4.")


def parse_request(data) -> tuple[int, int, str]:
    if not isinstance(data, dict):
        raise InputError("INVALID_JSON_OBJECT", "The JSON body must be an object.")
    if "non_preferred" in data:
        raise InputError("LEGACY_PARAMETER", "Use rarely_read instead of non_preferred.")
    required = {"preferred", "rarely_read", "participant_id"}
    missing = required - data.keys()
    if missing:
        names = ", ".join(sorted(missing))
        raise InputError("MISSING_PARAMETER", f"Missing parameter(s): {names}.")
    if set(data) - required:
        raise InputError("UNEXPECTED_PARAMETER", "Only preferred, rarely_read and participant_id are accepted.")
    preferred = parse_topic(data["preferred"], "preferred")
    rarely_read = parse_topic(data["rarely_read"], "rarely_read")
    if preferred == rarely_read:
        raise InputError("SAME_TOPICS", "preferred and rarely_read must be different.")
    participant_id = data["participant_id"]
    if not isinstance(participant_id, str):
        raise InputError("INVALID_PARTICIPANT_ID", "participant_id must be a non-empty text identifier.")
    participant_id = participant_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9._:\-]{1,128}", participant_id):
        raise InputError("INVALID_PARTICIPANT_ID", "participant_id must contain 1-128 letters, digits, underscores, dots, colons or hyphens.")
    return preferred, rarely_read, participant_id


def assign_articles(materials: Materials, preferred_code: int, rarely_read_code: int, participant_id: str) -> dict:
    preferred, rarely_read = TOPICS[preferred_code], TOPICS[rarely_read_code]
    # Fixed inputs produce a stable hash order, independent of global random state, R scores and workbook row order.
    identity = [SELECTION_METHOD, materials.deployment_id, materials.workbook_sha256,
                participant_id, preferred_code, rarely_read_code]
    seed = hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).digest()
    response = {
        "Status": "ok",
        "Deployment_ID": materials.deployment_id,
        "Pool_SHA256": materials.workbook_sha256,
        "Assignment_ID": "",
        "Preferred_Code": preferred_code,
        "Preferred_Topic": preferred,
        "Rarely_Read_Code": rarely_read_code,
        "Rarely_Read_Topic": rarely_read,
        "Returned_Count": 12,
    }
    selected_ids = []
    for sheet_name, prefix in CATEGORIES:
        pool_key = (sheet_name, preferred, "" if sheet_name == "Normal" else rarely_read)
        candidates = materials.pools[pool_key]
        def draw_key(article):
            payload = seed + b"\x00" + sheet_name.encode("utf-8") + b"\x00" + article.article_id.encode("utf-8")
            return hashlib.sha256(payload).digest(), article.article_id
        for position, article in enumerate(sorted(candidates, key=draw_key)[:4], 1):
            stem = f"{prefix}_Article{position}"
            response[f"{stem}_ID"] = article.article_id
            response[f"{stem}_Title"] = article.title
            response[f"{stem}_Text"] = article.text
            response[f"{stem}_Topic"] = article.primary_topic
            selected_ids.append(article.article_id)
    response["Assignment_ID"] = hashlib.sha256(seed + json.dumps(selected_ids, separators=(",", ":")).encode("utf-8")).hexdigest()
    return response


def create_app(base_dir: Path = BASE_DIR) -> Flask:
    materials = load_materials(Path(base_dir))
    application = Flask(__name__)
    application.config.update(MAX_CONTENT_LENGTH=16 * 1024, JSON_SORT_KEYS=False)
    application.json.ensure_ascii = False
    application.json.sort_keys = False

    @application.after_request
    def response_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @application.errorhandler(InputError)
    def input_error(error):
        return jsonify(Status="error", Error_Code=error.code, Error_Message=error.message), error.status

    @application.errorhandler(HTTPException)
    def http_error(error):
        return jsonify(Status="error", Error_Code=f"HTTP_{error.code}", Error_Message=error.name), error.code

    @application.get("/")
    @application.get("/health")
    def health():
        return jsonify(Status="ready", Deployment_ID=materials.deployment_id, Pool_SHA256=materials.workbook_sha256,
                       Normal_Count=materials.counts["Normal"], LowUnexpectedness_Count=materials.counts["LowUnexpectedness"],
                       HighUnexpectedness_Count=materials.counts["HighUnexpectedness"])

    @application.post("/generate-recommendation")
    def generate_recommendation():
        if not request.is_json:
            raise InputError("JSON_REQUIRED", "Use Content-Type application/json.", 415)
        try:
            data = request.get_json()
        except BadRequest:
            raise InputError("MALFORMED_JSON", "The request body is not valid JSON.") from None
        preferred, rarely_read, participant_id = parse_request(data)
        return jsonify(assign_articles(materials, preferred, rarely_read, participant_id))

    return application


app = create_app()

if __name__ == "__main__":
    # Local entry point; Railway uses the Gunicorn command in railpack.json.
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)
