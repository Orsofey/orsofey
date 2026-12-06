# GitHub Streak

An active day has **at least one authored commit OR one opened pull request OR
one submitted pull request review**. Multiple actions on the same day count as
one day. Issues, comments, stars, releases, creating repositories and automated
commits authored by bots do not qualify.

- Days use **UTC**. Today remains open: yesterday's streak is kept until the end
  of today. A completed inactive day resets the current streak.
- `Active Days` counts qualifying days, rather than summing overlapping API data.
- Historical commits, PRs and reviews come from GitHub's GraphQL contributions
  API. Recent events additionally provide authored commits from other branches,
  opened PRs and submitted reviews, including accessible private activity.
  Commit dates use the author's timestamp, converted to UTC;
  pushing someone else's commit does not count.
- GitHub only provides a limited recent events feed (up to 300 events, retained
  for up to 90 days). Non-default-branch commits outside that feed cannot be
  recovered through it. Qualifying dates are saved in
  `.github/data/streak-days.json` so future feed expiry does not erase them.
- By default the workflow uses the repository's built-in `GITHUB_TOKEN`, which
  cannot read private activity in other repositories. To include that activity,
  add an Actions repository secret named `STREAK_TOKEN` containing a personal
  token with read access to the relevant repositories (a fine-grained token needs
  Contents and Pull requests read permissions). The token is used only for API
  reads; checkout's built-in token still pushes the generated card. The account's
  private contribution visibility setting can also limit GraphQL history.
- The card updates hourly through `.github/workflows/streak.yml`, and can also be
  refreshed using **Actions → GitHub Streak → Run workflow**. GitHub scheduling,
  contribution indexing and image caching can delay visibility.
- On an API failure, the workflow fails and keeps the last successful card.
  Only dates are saved; repository names and commit contents are not published.

Local generation (requires Python 3.12 and authenticated GitHub CLI):

```sh
python -m unittest discover -s .github/scripts -p 'test_update_streak.py'
python .github/scripts/update_streak.py --user Orsofey
```
