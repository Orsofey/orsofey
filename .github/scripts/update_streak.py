"""Generate the profile streak from authored commits, opened PRs and submitted reviews."""

import argparse
from datetime import date, datetime, timedelta, timezone
from html import escape
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".github/data/streak-days.json"
CARD = ROOT / "assets/streak.svg"
UTC = timezone.utc


def api(endpoint, query=None):
    args = ["gh", "api", endpoint]
    body = None
    if query is not None:
        args += ["--input", "-"]
        body = json.dumps({"query": query})
    result = subprocess.run(args, input=body, text=True, encoding="utf-8", capture_output=True)
    if result.returncode:
        # Never echo response bodies or credentials into workflow logs.
        raise RuntimeError(f"GitHub API request failed (exit {result.returncode})")
    response = json.loads(result.stdout)
    if isinstance(response, dict) and response.get("errors"):
        raise RuntimeError("GitHub GraphQL returned errors")
    return response


def day_of(timestamp):
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(UTC).date()


def contribution_days(collection):
    """Exclude issues, repository creation, comments, stars and bot activity."""
    days = set()
    for repository in collection["commitContributionsByRepository"]:
        for node in repository["contributions"]["nodes"]:
            if node["commitCount"] > 0:
                days.add(day_of(node["occurredAt"]))
    for field in ("pullRequestContributions", "pullRequestReviewContributions"):
        days.update(day_of(node["occurredAt"]) for node in collection[field]["nodes"])
    return days


def fetch_contributions(username, start, end):
    connection = "nodes { occurredAt } pageInfo { hasNextPage }"
    query = """query {
      user(login: %s) {
        contributionsCollection(from: %s, to: %s) {
          commitContributionsByRepository(maxRepositories: 100) {
            contributions(first: 100) {
              nodes { occurredAt commitCount }
              pageInfo { hasNextPage }
            }
          }
          pullRequestContributions(first: 100) { %s }
          pullRequestReviewContributions(first: 100) { %s }
        }
      }
    }""" % (
        json.dumps(username), json.dumps(start.isoformat()), json.dumps(end.isoformat()),
        connection, connection,
    )
    user = api("graphql", query)["data"]["user"]
    if user is None:
        raise RuntimeError("GitHub user not found")
    collection = user["contributionsCollection"]
    repositories = collection["commitContributionsByRepository"]
    connections = [repo["contributions"] for repo in repositories]
    connections += [collection[field] for field in (
        "pullRequestContributions", "pullRequestReviewContributions",
    )]
    # Split a busy interval rather than silently discarding its oldest activity.
    if len(repositories) == 100 or any(item["pageInfo"]["hasNextPage"] for item in connections):
        if end - start <= timedelta(seconds=1):
            raise RuntimeError("Contribution interval exceeds GitHub API limits")
        midpoint = start + (end - start) / 2
        return fetch_contributions(username, start, midpoint) | fetch_contributions(username, midpoint, end)
    return contribution_days(collection)


def authored_days(commits, username):
    return {
        day_of(commit["commit"]["author"]["date"])
        for commit in commits
        if (commit.get("author") or {}).get("login", "").casefold() == username.casefold()
    }


def fetch_push_days(username):
    """Include branch pushes and private activity when the token can access it."""
    days = set()
    seen = set()
    for page in range(1, 4):  # GitHub's events feed exposes at most 300 recent events.
        events = api(f"users/{username}/events?per_page=100&page={page}")
        for event in events:
            payload = event["payload"]
            if (event["type"] == "PullRequestEvent" and payload.get("action") == "opened") or (
                event["type"] == "PullRequestReviewEvent" and payload.get("action") == "created"
            ):
                days.add(day_of(event["created_at"]))
            if event["type"] != "PushEvent":
                continue
            repo = event["repo"]["name"]
            before, head = payload.get("before"), payload.get("head")
            if not head or (repo, head) in seen:
                continue
            seen.add((repo, head))
            if not before or set(before) == {"0"}:
                # A new branch has no comparison base; only its head is verifiable.
                days |= authored_days([api(f"repos/{repo}/commits/{head}")], username)
                continue
            compare_page = 1
            while True:
                comparison = api(f"repos/{repo}/compare/{before}...{head}?per_page=100&page={compare_page}")
                commits = comparison["commits"]
                days |= authored_days(commits, username)
                if compare_page * 100 >= comparison["total_commits"]:
                    break
                compare_page += 1
        if len(events) < 100:
            break
    return days


def streaks(days, today):
    days = sorted(day for day in set(days) if day <= today)
    longest = (0, None, None)
    length = 0
    start = previous = None
    for day in days:
        if previous is not None and day == previous + timedelta(days=1):
            length += 1
        else:
            length, start = 1, day
        if length > longest[0]:
            longest = (length, start, day)
        previous = day
    # An unfinished day does not break yesterday's streak.
    current = (length, start, previous) if previous in (today, today - timedelta(days=1)) else (0, None, None)
    return current, longest


def date_range(start, end):
    if start is None:
        return "No activity yet"
    label = lambda day: f"{day.day} {day:%b %Y}"
    return label(start) if start == end else f"{label(start)} – {label(end)}"


def render(days, today, username):
    current, longest = streaks(days, today)
    total = len({day for day in days if day <= today})
    title = f"{username}: Current Streak {current[0]} days, Longest Streak {longest[0]} days"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="495" height="195" viewBox="0 0 495 195" role="img" aria-labelledby="title desc">
  <title id="title">{escape(title)}</title>
  <desc id="desc">An active UTC day has at least one authored commit, opened pull request or submitted pull request review. Updated {today.isoformat()}. Today may still be completed.</desc>
  <style>
    @media (prefers-reduced-motion: no-preference) {{
      .streak-star {{ animation: sparkle 3s steps(3, end) infinite alternate; }}
      .streak-snow {{ animation: sparkle 3s -1.5s steps(3, end) infinite alternate; }}
    }}
    @keyframes sparkle {{ 0%, 20% {{ opacity: .55; }} 80%, 100% {{ opacity: 1; }} }}
  </style>
  <path d="M8 1h479v7h7v179h-7v7H8v-7H1V8h7Z" fill="#080D36" stroke="#3759BB" stroke-width="2" shape-rendering="crispEdges"/>

  <g class="streak-snow" fill="#53E8FF" shape-rendering="crispEdges">
    <path d="M22 22h3v3h3v3h-3v3h-3v-3h-3v-3h3Zm450 0h3v3h3v3h-3v3h-3v-3h-3v-3h3Z"/>
    <path d="M33 36h3v3h-3Zm428 0h3v3h-3ZM20 165h3v3h-3Zm453 0h3v3h-3Z" opacity=".55"/>
  </g>
  <g stroke="#3759BB"><path d="M165 28v142M330 28v142"/></g>
  <g font-family="Segoe UI, Ubuntu, sans-serif" text-anchor="middle">
    <g fill="#53E8FF">
      <text x="82.5" y="80" font-size="28" font-weight="700">{total}</text>
      <text x="82.5" y="116" font-size="14">Active Days</text>
      <text x="412.5" y="80" font-size="28" font-weight="700">{longest[0]}</text>
      <text x="412.5" y="116" font-size="14">Longest Streak</text>
    </g>
    <path d="M231 32h33v7h8v8h8v10h6v28h-6v10h-8v8h-8v7h-33v-7h-8v-8h-8V85h-6V57h6V47h8v-8h8Z" fill="none" stroke="#BB95FF" stroke-width="4" shape-rendering="crispEdges"/>
    <path class="streak-star" d="M245 15h5v5h5v5h5v5h-5v5h-5v5h-5v-5h-5v-5h-5v-5h5v-5h5Z" fill="#FFE08A" stroke="#080D36" stroke-width="2" shape-rendering="crispEdges"/>
    <text x="247.5" y="80" fill="#BB95FF" font-size="28" font-weight="700">{current[0]}</text>
    <text x="247.5" y="140" fill="#53E8FF" font-size="14" font-weight="700">Current Streak</text>
    <g fill="#EDF7FF" font-size="10">
      <text x="82.5" y="146">Commit · Review · PR</text>
      <text x="247.5" y="166">{date_range(current[1], current[2])}</text>
      <text x="412.5" y="146">{date_range(longest[1], longest[2])}</text>
    </g>
    <text x="82.5" y="166" fill="#AAB7EE" font-size="10">Updated {today.isoformat()} UTC</text>
  </g>
</svg>
'''


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--user", default="Orsofey")
    args = parser.parse_args()
    today = datetime.now(UTC).date()
    profile = api(f"users/{args.user}")
    created = day_of(profile["created_at"])
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    if state and state.get("username", "").casefold() != args.user.casefold():
        raise RuntimeError("Streak history belongs to a different user")
    days = {date.fromisoformat(day) for day in state.get("days", [])}
    # Rebuild the initial history, then refresh the last two years to include
    # delayed GitHub indexing, preserving older and non-default-branch activity.
    first_year = max(created.year, today.year - 1) if state else created.year
    for year in range(first_year, today.year + 1):
        start = datetime(year, 1, 1, tzinfo=UTC)
        end = min(datetime(year, 12, 31, 23, 59, 59, tzinfo=UTC), datetime.now(UTC))
        days |= fetch_contributions(args.user, start, end)
    days |= fetch_push_days(args.user)
    days = {day for day in days if created <= day <= today}
    # Write only after every API request succeeds. No fabricated fallback data.
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"username": args.user, "timezone": "UTC", "days": [day.isoformat() for day in sorted(days)]}, indent=2) + "\n", encoding="utf-8")
    CARD.write_text(render(days, today, args.user), encoding="utf-8")
    current, longest = streaks(days, today)
    print(f"Generated streak: {current[0]} current, {longest[0]} longest, {len(days)} active days (UTC)")


if __name__ == "__main__":
    main()
