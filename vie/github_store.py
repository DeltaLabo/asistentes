"""Private GitHub persistence: isolated review branches, immutable IDs and audit receipts."""

import base64
from datetime import datetime, timezone
import json
import re
import secrets
import string
from urllib.parse import quote
from uuid import UUID

import requests

from vie.data import attach_staff, PATHS, key_for, read_table, require, validate_record, write_table
from vie.research import research_conflicts
from vie.project_ids import PROJECT_DATASETS, project_id


class GitHubError(Exception):
    pass


class Conflict(GitHubError):
    pass


class VIEStore:
    def __init__(self, token, repository="DeltaLabo/vie", branch="main", *, staff_token="", staff_repository="DeltaLabo/staff", staff_branch="main"):
        self.staff_token, self.staff_repository, self.staff_branch = staff_token, staff_repository, staff_branch
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
            raise ValueError("Repository must use owner/name format.")
        self.token, self.repository, self.branch = token, repository, branch
        self.base = f"https://api.github.com/repos/{repository}"

    def request(self, method, path, payload=None, params=None, optional=False):
        try:
            result = requests.request(method, self.base + path, json=payload, params=params,
                headers={"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                         "X-GitHub-Api-Version": "2022-11-28"}, timeout=(5, 20))
        except requests.RequestException:
            raise GitHubError("GitHub did not confirm the operation. Retry the same form with the same details.") from None
        if optional and result.status_code == 404:
            return None
        if result.status_code in (409, 422):
            raise Conflict("GitHub rejected a concurrent or invalid change. Refresh and review the latest data.")
        if not 200 <= result.status_code < 300:
            raise GitHubError(f"GitHub access failed (HTTP {result.status_code}). Check token access to the private repository.")
        try:
            return result.json()
        except ValueError:
            raise GitHubError("GitHub returned an invalid response. Retry the same form.") from None

    def head(self, branch=None, optional=False):
        result = self.request("GET", f"/git/ref/heads/{quote(branch or self.branch, safe='/')}", optional=optional)
        return result["object"]["sha"] if result else None

    def read(self, path, sha, optional=False):
        result = self.request("GET", f"/contents/{quote(path, safe='/')}", params={"ref": sha}, optional=optional)
        if result is None:
            return None
        try:
            if result.get("encoding") != "base64":
                raise ValueError
            return base64.b64decode(result["content"], validate=False).decode("utf-8-sig")
        except (ValueError, UnicodeError):
            raise GitHubError("The repository file is not supported UTF-8 text.") from None

    def snapshot(self, sha=None):
        sha = sha or self.head()
        from vie.directory import load_directory
        tables = {name: read_table(self.read(path, sha), name) for name, path in PATHS.items()}
        return attach_staff(tables, load_directory(self.staff_token, self.staff_repository, self.staff_branch))

    def pull_request(self, branch):
        owner = self.repository.split("/")[0]
        prs = self.request("GET", "/pulls", params={"head": f"{owner}:{branch}", "state": "all", "per_page": 1})
        return prs[0] if prs else None

    def reserve_id(self, dataset, parent, occupied, requested=""):
        if requested:
            project_id(requested)
        for _ in range(100):
            code = requested or ("".join(secrets.choice(string.ascii_uppercase) for _ in range(4 if dataset in PROJECT_DATASETS else 3)) + "".join(secrets.choice(string.digits) for _ in range(2)))
            if code in occupied:
                if requested:
                    raise ValueError("This project ID is already in use.")
                continue
            namespace = "projects" if dataset in PROJECT_DATASETS else "assistants" if dataset == "staff" else dataset
            ref = f"tags/assistants-ids/{namespace}/{code}"
            try:
                self.request("POST", "/git/refs", {"ref": "refs/" + ref, "sha": parent})
                return code
            except Conflict:
                if requested:
                    raise ValueError("This project ID is already reserved. Choose another ID or link the existing project.") from None
                if self.request("GET", f"/git/ref/{ref}", optional=True) is None:
                    raise
                occupied.add(code)
        raise ValueError("Could not allocate an unused ID. Try again.")

    def propose(self, request_id, dataset, values, person, reason, original=None):
        operation = UUID(request_id).hex
        if dataset not in ("hours1", "hours2", "eligibility"):
            raise ValueError("Asistentes only accepts VIE appointments and costing categories.")
        person, reason = require(person, "Recorded by", 100), require(reason, "Reason / note")
        branch = f"vie/change-{operation}"
        receipt_path = f"data/requests/{operation}.json"
        request = {"dataset": dataset, "values": values, "original": original, "person": person, "reason": reason}
        branch_sha = self.head(branch, optional=True)
        if branch_sha:
            receipt_text = self.read(receipt_path, branch_sha, optional=True)
            if receipt_text is None:
                # Review branches made before the folder cleanup retain their
                # original receipt location. Recover them without resubmitting.
                receipt_text = self.read(f"requests/{operation}.json", branch_sha)
            receipt = json.loads(receipt_text)
            saved_request = dict(receipt["request"])
            if saved_request.get("dataset") == "assistants":
                saved_request["dataset"] = "staff"
            if saved_request != request:
                raise ValueError("This request already has different details. Start another change.")
            previous = self.pull_request(branch)
            if previous:
                return previous["html_url"]
        else:
            parent = self.head()
            tables = self.snapshot(parent)
            fields, rows = tables[dataset]
            updated = validate_record(dataset, values, tables)
            if original is None:
                row = dict.fromkeys(fields, "") | updated
                if "id" in fields:
                    requested = project_id(values["id"]) if dataset in PROJECT_DATASETS and "id" in values else ""
                    occupied = {item["id"] for item in rows}
                    linked = next((item for item in tables["projects"][1] if item["id"] == requested), None) if dataset == "research_projects" and requested else None
                    counterpart = linked or (next((item for item in tables["research_projects"][1] if item["id"] == requested), None) if dataset == "projects" and requested else None)
                    if counterpart and requested not in occupied and self.request("GET", f"/git/ref/tags/assistants-ids/projects/{requested}", optional=True):
                        row["id"] = requested
                    else:
                        row["id"] = self.reserve_id(dataset, parent, occupied, requested)
                before = None
            else:
                matches = [item for item in rows if key_for(dataset, item) == key_for(dataset, original)]
                if len(matches) != 1:
                    raise ValueError("The original record is missing or ambiguous. Refresh before editing.")
                row, before = matches[0], dict(matches[0])
                if "id" in values and values["id"] != original.get("id"):
                    raise ValueError("IDs cannot be changed.")
                changed = {key: value for key, value in updated.items() if value != str(original.get(key, "")).strip()}
                if not changed:
                    raise ValueError("There are no changes to submit.")
                if any(row[key].strip() != str(original.get(key, "")).strip() for key in changed):
                    raise ValueError("The record changed after the form was opened. Refresh and review it again.")
                row.update(changed)
                # Validate the final merged record, not only the stale form.
                validate_record(dataset, row, tables)
            research_conflicts(dataset, row, rows)
            if any(item is not row and key_for(dataset, item) == key_for(dataset, row) for item in rows):
                raise ValueError("This record key is already registered. Edit the existing record instead.")
            if original is None:
                rows.append(row)
            receipt = {"id": operation, "timestamp": datetime.now(timezone.utc).isoformat(),
                       "request": request, "before": before, "after": dict(row)}
            commit = self.request("GET", f"/git/commits/{parent}")
            tree = self.request("POST", "/git/trees", {"base_tree": commit["tree"]["sha"], "tree": [
                {"path": PATHS[dataset], "mode": "100644", "type": "blob", "content": write_table(fields, rows)},
                {"path": receipt_path, "mode": "100644", "type": "blob", "content": json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"},
            ]})
            saved = self.request("POST", "/git/commits", {"message": f"Propose VIE change: {dataset}", "tree": tree["sha"], "parents": [parent]})
            try:
                self.request("POST", "/git/refs", {"ref": "refs/heads/" + branch, "sha": saved["sha"]})
            except Conflict:
                # Another attempt may have saved this operation. Verify its receipt.
                if self.head(branch, optional=True) is None:
                    raise
                return self.propose(request_id, dataset, values, person, reason, original)
        result = self.request("POST", "/pulls", {
            "title": f"VIE: {dataset} ({'edit' if original else 'add'})",
            "head": branch, "base": self.branch,
            "body": f"Requested by {person}.\n\nReason: {reason}\n\nReview the changed record and request receipt before merging. This proposal preserves existing IDs and does not update the approved data until merged.",
        })
        return result["html_url"]
